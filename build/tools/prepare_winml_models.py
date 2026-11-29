"""从已核验的官方 ONNX 准备运行目录，单独派生 UVDoc 网格输出。"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / 'build/staging'


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def derive_grid(source, target):
    import onnx
    from onnx import TensorProto, helper

    model = onnx.load_model(source, load_external_data=False)
    if len(model.graph.output) != 1 or any(item.data_location == TensorProto.EXTERNAL for item in model.graph.initializer):
        raise ValueError('UVDoc 输出集合或内嵌权重形式有变化')
    # 官方矫正图的直接生产者必须仍是 GridSample，或仅经过输出别名 Identity。
    producers = {out: node for node in model.graph.node for out in node.output if out}
    original = model.graph.output[0].name
    node = producers[original]
    seen = set()
    while node.op_type == 'Identity':
        if node.input[0] in seen:
            raise ValueError('UVDoc 输出别名形成环')
        seen.add(node.input[0])
        node = producers[node.input[0]]
    if node.op_type != 'GridSample' or len(node.input) != 2 or node.domain not in ('', 'ai.onnx'):
        raise ValueError('找不到矫正图的标准 ONNX GridSample，不猜测坐标来源')
    attrs = {item.name: helper.get_attribute_value(item) for item in node.attribute}
    corners = attrs.get('align_corners', 0)
    if corners not in (0, 1) or original == node.input[1]:
        raise ValueError('UVDoc 网格语义无效')
    grid = node.input[1]
    model.graph.output.append(helper.make_tensor_value_info(grid, TensorProto.FLOAT, [None, None, None, 2]))
    onnx.checker.check_model(model)
    with target.open('xb') as out:
        out.write(model.SerializeToString())
    # 从实际写出的派生件删去新增输出，应恢复完全相同的模型描述与权重。
    reread = onnx.load_model(target, load_external_data=False)
    removed = reread.graph.output.pop()
    if removed.name != grid or reread.SerializeToString(deterministic=True) != onnx.load_model(
            source, load_external_data=False).SerializeToString(deterministic=True):
        raise ValueError('派生件改变了新增网格以外的模型内容')
    return {'imageOutput': original, 'gridOutput': grid, 'alignCorners': bool(corners),
            'learnedWeightsChanged': False, 'opsChanged': False}


def verify_input(root, name, record):
    source = root / name
    weight, config = source / 'inference.onnx', source / 'inference.yml'
    check = sibling('prepare_winml_sdk').plain
    for path in (weight, config):
        check(path)
    if weight.stat().st_size != record['onnxBytes'] or digest(weight) != record['onnxSha256']:
        raise ValueError(f'模型权重与授权锁不符：{name}')
    if config.stat().st_size != record['configBytes']:
        raise ValueError(f'预处理配置长度不符：{name}')
    raw = config.read_bytes()
    header = f'blob {len(raw)}\0'.encode('ascii')
    if hashlib.sha1(header + raw).hexdigest() != record['configGitBlob']:
        raise ValueError(f'预处理配置与固定 Git blob 不符：{name}')
    return weight, raw


def roles_config(settings):
    det = settings['text_detection']['PostProcess']
    rec = settings['text_recognition']['PostProcess']
    if det['name'] != 'DBPostProcess' or rec['name'] != 'CTCLabelDecode':
        raise ValueError('检测或识别图的后处理已更换')
    characters = rec['character_dict']
    if not isinstance(characters, list) or not 0 < len(characters) <= 25000 or not all(isinstance(s, str) and s for s in characters):
        raise ValueError('识别字典长度或字符无效')
    angles = {}
    for name, expected in (('doc_orientation', {0, 90, 180, 270}), ('textline_orientation', {0, 180})):
        labels = settings[name]['PostProcess']['Topk']['label_list']
        angle = [int(str(word).removesuffix('_degree')) for word in labels]
        if set(angle) != expected or len(angle) != len(expected):
            raise ValueError(f'方向模型类别与锁定契约不符：{name}')
        angles[name] = angle
    layout_labels = settings['document_layout']['label_list']
    if not isinstance(layout_labels, list) or len(layout_labels) != 25 or not all(isinstance(s, str) and s for s in layout_labels):
        raise ValueError('版面类别不完整')
    return {'db': {name: det[name] for name in ('thresh', 'box_thresh', 'max_candidates', 'unclip_ratio')},
            'characters': ['', *characters, ' '], 'angles': angles, 'layoutLabels': layout_labels}


def prepare(source, output, tooling):
    check = sibling('prepare_winml_sdk').plain
    source, output, tooling = map(check, (source, output, tooling))
    for path in (source, output, tooling):
        path.relative_to(STAGING)
    if output.exists() or not output.parent.is_dir() or not tooling.is_dir():
        raise ValueError('使用新模型运行目录和本次锁定的构建工具目录')
    models, total = sibling('fetch_winml_models').read_lock(ROOT / 'build/winml-models-windows-x64.lock.json')
    if shutil.disk_usage(output.parent).free < 10 * 1024**3 + total + 64 * 1024**2:
        raise RuntimeError('没有足够的模型准备预算')
    sys.path.insert(0, str(tooling))
    import yaml

    inputs, settings = {}, {}
    for name, entry in models.items():
        path, raw = verify_input(source, name, entry)
        inputs[name] = path
        settings[name] = yaml.safe_load(raw)
    model_config = roles_config(settings)
    output.mkdir()
    output_info = {}
    for name, path in inputs.items():
        dest = output / name
        dest.mkdir()
        target = dest / 'inference.onnx'
        added = derive_grid(path, target) if name == 'doc_unwarp' else {}
        if not added:
            shutil.copyfile(path, target)
        checksum = digest(target)
        if not added and checksum != models[name]['onnxSha256']:
            raise ValueError(f'未派生模型复制后摘要不符：{name}')
        output_info[name] = {'bytes': target.stat().st_size, 'sha256': checksum,
            'originalSha256': models[name]['onnxSha256'], 'revision': models[name]['revision'], **added}
    with (output / 'model-config.json').open('x', encoding='utf-8') as out:
        json.dump({'format': 'umi-winml-model-config-v1', 'models': output_info, **model_config}, out, ensure_ascii=False, indent=2)
        out.write('\n')
    print(json.dumps({'preparedModels': len(output_info), 'uvdoc': output_info['doc_unwarp'],
                      'ctcClasses': len(model_config['characters'])}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'output', 'tooling'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--uvdoc-grid-authorized', action='store_true')
    options = parser.parse_args()
    if not options.uvdoc_grid_authorized:
        parser.error('须明确授权创建局部 UVDoc 派生模型')
    prepare(options.source, options.output, options.tooling)
