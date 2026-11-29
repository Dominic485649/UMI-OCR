"""插件发现时可读取的设置；不会导入图像处理或推理依赖。"""
from __future__ import annotations

import math
import re


MODEL = 'PP-OCRv6_medium'
DEFAULT = {'device': 'gpu', 'adapterIndex': -1, 'docOrientation': True, 'undistort': 'auto',
           'textlineOrientation': 'on', 'longSide': 4000, 'recBatchSize': 6, 'scoreThreshold': 0.45}
SWITCHES = [['off', '关闭'], ['auto', '按任务自动'], ['on', '启用']]


def _number(title, default, low, high, **extra):
    return {'title': title, 'default': default, 'min': low, 'max': high, 'isInt': type(default) is int,
            'advanced': True, **extra}


CONFIG = {
    'global_options': {
        'title': 'PP-OCRv6 Windows ML', 'modelName': MODEL, 'type': 'group',
        'device': {'title': '推理设备', 'default': 'gpu', 'optionsList': [['gpu', 'DirectML GPU'], ['cpu', 'CPU']],
                   'toolTip': 'GPU 模式只接受物理 DirectX 12 显卡；不可用时提示错误，不回退到 CPU。'},
        'adapterIndex': _number('DirectML 适配器序号', -1, -1, 255,
                                toolTip='仅用于 GPU；-1 自动选择物理显卡。'),
    },
    'local_options': {
        'title': '模型参数', 'type': 'group', 'modelName': MODEL,
        'detModel': {'default': MODEL, 'optionsList': [[MODEL, MODEL]]},
        'recModel': {'default': MODEL, 'optionsList': [[MODEL, MODEL]]},
        'docOrientation': {'title': '文档方向分类', 'default': True},
        'undistort': {'title': '文档去扭曲', 'default': 'auto', 'optionsList': SWITCHES,
                      'toolTip': '按任务自动时，截图关闭，批量图片和文档启用。'},
        'textlineOrientation': {'title': '文本行方向分类', 'default': 'on', 'optionsList': SWITCHES},
        'longSide': _number('长边限制', 4000, 640, 8000, unit='px',
                            toolTip='图片超出单块预算时带重叠分块；检测输入仍受模型上限约束。'),
        'recBatchSize': _number('识别批量上限', 6, 1, 64,
                                toolTip='运行时按图形和张量字节预算拆批，不丢弃文本行。'),
        'scoreThreshold': _number('置信度阈值', 0.45, 0.0, 1.0),
        'taskType': {'type': 'text', 'default': 'screenshot', 'save': False},
    },
}


def _integer(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high or int(value) != value:
        raise ValueError(f'整数设置必须在 {low} 到 {high} 之间。')
    return int(value)


def normalize(global_options, local_options):
    source = {**DEFAULT, **global_options, **(local_options or {})}
    device = source['device']
    adapter = _integer(source['adapterIndex'], -1, 255)
    if isinstance(device, str) and re.fullmatch(r'gpu:[0-9]{1,3}', device):
        explicit = _integer(int(device.split(':')[1]), 0, 255)
        if adapter not in (-1, explicit):
            raise ValueError('GPU 设备与适配器序号不一致。')
        device, adapter = 'gpu', explicit
    if device not in ('cpu', 'gpu'):
        raise ValueError('设备必须是 cpu、gpu 或 gpu:N。')
    if any(source.get(name, MODEL) != MODEL for name in ('detModel', 'recModel')):
        raise ValueError('当前锁定的检测和识别模型均为 PP-OCRv6_medium。')
    undistort, textline = source['undistort'], source['textlineOrientation']
    if undistort not in ('off', 'on', 'auto') or textline not in ('off', 'on', 'auto') or type(source['docOrientation']) is not bool:
        raise ValueError('文档或文本行方向/矫正设置无效。')
    score = source['scoreThreshold']
    timeout = source.get('taskTimeoutSeconds', 300)
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError('置信度阈值必须在 0 到 1 之间。')
    if type(timeout) not in (int, float) or not 1 <= timeout <= 300:
        raise ValueError('任务时间预算必须在 1 到 300 秒之间。')
    batch_task = source.get('taskType') in ('batch', 'document')
    return ({'device': device, 'adapterIndex': adapter if device == 'gpu' else -1,
             'docOrientation': source['docOrientation'],
             'useDocUnwarping': undistort == 'on' or undistort == 'auto' and batch_task,
             'useTextlineOrientation': textline == 'on' or textline == 'auto' and batch_task,
             'longSide': _integer(source['longSide'], 640, 8000), 'recBatchSize': _integer(source['recBatchSize'], 1, 64),
             'scoreThreshold': float(score)}, float(timeout))
