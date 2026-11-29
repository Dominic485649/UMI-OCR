"""Windows ML 原生推理进程的有限 JSON Lines + 张量协议。"""
from __future__ import annotations

import json
import math
from pathlib import Path
import queue
import subprocess
import threading

import numpy as np


MAX_HEADER = 128 * 1024
MAX_TENSOR_BYTES = 256 * 1024**2
MAX_RANK = 8
MAX_BINDINGS = 24
DTYPES = frozenset({'float16', 'float32', 'float64', 'int8', 'int16', 'int32', 'int64', 'uint8', 'bool'})


class WinMLError(RuntimeError):
    pass


def _tensor_size(shape, dtype):
    if (not isinstance(shape, list) or len(shape) > MAX_RANK or dtype not in DTYPES
            or any(type(value) is not int or value < 0 or value > MAX_TENSOR_BYTES for value in shape)):
        raise WinMLError('Windows ML 张量类型或维度无效。')
    count = math.prod(shape) * np.dtype(dtype).itemsize
    if count > MAX_TENSOR_BYTES:
        raise WinMLError('Windows ML 张量超过字节预算。')
    return count


def _read_tensor(stream, item):
    shape, dtype = item.get('shape'), item.get('type')
    length = _tensor_size(shape, dtype)
    if type(item.get('bytes')) is not int or item['bytes'] != length:
        raise WinMLError('Windows ML 输出张量长度与声明不符。')
    payload = bytearray(length)
    view = memoryview(payload)
    while view:
        got = stream.readinto(view)
        if not got:
            raise WinMLError('Windows ML worker 输出张量截断。')
        view = view[got:]
    return np.frombuffer(payload, dtype=dtype).reshape(shape)


class WinMLWorker:
    """一个 worker 绑定一个设备。超时或协议异常即废弃进程，不复用剩余帧。"""

    def __init__(self, executable, model_root, *, device='cpu', adapter=-1, profile_dir=None, stderr=None):
        if device not in {'cpu', 'gpu'} or type(adapter) is not int or not -1 <= adapter <= 255 or device == 'cpu' and adapter != -1:
            raise ValueError('Windows ML 设备或适配器序号无效。')
        executable = Path(executable).absolute()
        model_root = Path(model_root).absolute()
        argv = [str(executable), str(model_root), device, str(adapter)]
        if profile_dir is not None:
            argv.append(str(Path(profile_dir).absolute()))
        self.device = device
        self._pending = queue.Queue(maxsize=1)
        self._serialized = threading.Lock()
        self._models = {}
        self._process = subprocess.Popen(
            argv, cwd=executable.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self._pipe = threading.Thread(target=self._communicate, name='umi-winml-ipc', daemon=True)
        self._pipe.start()

    def _communicate(self):
        stdin, stdout = self._process.stdin, self._process.stdout
        while True:
            command, payloads, result = self._pending.get()
            if command is None:
                return
            try:
                frame = json.dumps(command, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8') + b'\n'
                if len(frame) > MAX_HEADER:
                    raise WinMLError('Windows ML 命令超出预算。')
                stdin.write(frame)
                for payload in payloads:
                    stdin.write(payload)
                stdin.flush()
                line = stdout.readline(MAX_HEADER + 2)
                if not line.endswith(b'\n') or len(line) > MAX_HEADER + 1:
                    raise WinMLError('Windows ML worker 退出或返回无效帧。')
                reply = json.loads(line)
                if not isinstance(reply, dict) or type(reply.get('ok')) is not bool:
                    raise WinMLError('Windows ML worker 回应类型无效。')
                if not reply['ok']:
                    raise WinMLError(str(reply.get('error') or 'Windows ML worker 执行失败。'))
                outputs = {}
                if command['op'] == 'run':
                    fields = reply.get('outputs')
                    if not isinstance(fields, list) or not 0 < len(fields) <= MAX_BINDINGS:
                        raise WinMLError('Windows ML 输出张量清单无效。')
                    total = 0
                    for item in fields:
                        if not isinstance(item, dict):
                            raise WinMLError('Windows ML 输出张量描述无效。')
                        total += _tensor_size(item.get('shape'), item.get('type'))
                        name = item.get('name')
                        if total > MAX_TENSOR_BYTES or not isinstance(name, str) or not name or name in outputs:
                            raise WinMLError('Windows ML 输出重复或超过预算。')
                        outputs[name] = _read_tensor(stdout, item)
                result.put((reply, outputs))
            except (OSError, ValueError, TypeError, WinMLError) as error:
                result.put(WinMLError(str(error)))
                return
            if command['op'] == 'stop':
                return

    def _exchange(self, command, payloads=(), *, timeout=120):
        if not 0 < timeout <= 3600:
            raise ValueError('Windows ML 请求超时设置无效。')
        with self._serialized:
            if self._process.poll() is not None or not self._pipe.is_alive():
                raise WinMLError('Windows ML worker 不可用，必须重新启动。')
            result = queue.Queue(maxsize=1)
            self._pending.put_nowait((command, payloads, result))
            try:
                response = result.get(timeout=timeout)
            except queue.Empty as exc:
                self.cancel()
                raise WinMLError('Windows ML worker 请求超时。') from exc
            if isinstance(response, Exception):
                self.cancel()
                raise response
            return response

    def status(self, *, timeout=15):
        return self._exchange({'op': 'status'}, timeout=timeout)[0]

    def load(self, model, *, timeout=120, require_gpu=True):
        info = self._exchange({'op': 'load', 'model': model}, timeout=timeout)[0]
        if self.device == 'gpu' and require_gpu and not info.get('gpuQualified'):
            counters = info.get('cpuCriticalOps', {})
            raise WinMLError(f'请求 GPU，但模型 {model} 未满足 GPU 放置要求；CPU 核心算子：{counters}。')
        self._models[model] = info
        return info

    def run(self, model, tensors, *, timeout=120):
        try:
            spec = self._models[model]['inputs']
        except KeyError as error:
            raise WinMLError('Windows ML 模型尚未加载。') from error
        if set(tensors) != {item['name'] for item in spec}:
            raise WinMLError('输入张量名称与 Windows ML 模型不匹配。')
        rows, data, total = [], [], 0
        for item in spec:
            name, dtype = item['name'], item['type']
            array = np.asarray(tensors[name])
            shape = list(array.shape)
            length = _tensor_size(shape, dtype)
            expected = item['shape']
            if (array.dtype != np.dtype(dtype) or len(shape) != len(expected)
                    or any(actual <= 0 or fixed >= 0 and actual != fixed for actual, fixed in zip(shape, expected))):
                raise WinMLError(f'张量 {name} 的形状或类型不匹配。')
            total += length
            if total > MAX_TENSOR_BYTES:
                raise WinMLError('Windows ML 输入总量超过预算。')
            array = np.ascontiguousarray(array) if not array.flags.c_contiguous else array
            rows.append({'name': name, 'shape': shape, 'type': dtype, 'bytes': length})
            data.append(memoryview(array).cast('B'))
        return self._exchange({'op': 'run', 'model': model, 'inputs': rows}, data, timeout=timeout)[1]

    @property
    def alive(self):
        return self._process.poll() is None and self._pipe.is_alive()

    def cancel(self):
        # 只停止本实例创建的 worker；不接管或终止外部服务。
        if self._process.poll() is None:
            try:
                self._process.kill()
            except OSError:
                if self._process.poll() is None:
                    raise

    def close(self):
        if self._process.poll() is None and self._pipe.is_alive():
            try:
                self._exchange({'op': 'stop'}, timeout=5)
            except WinMLError:
                self.cancel()
        if self._process.poll() is None:
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.cancel()
                self._process.wait(timeout=5)
        if self._pipe.is_alive():
            try:
                self._pending.put_nowait((None, (), None))
            except queue.Full:
                pass
        self._pipe.join(timeout=3)
        self._process.stdin.close()
        self._process.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
