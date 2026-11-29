"""绑定 3.1.9 / CUDA 3.1.2 cu129 R2 的已审原归档及重装实测。"""
from __future__ import annotations

from pathlib import Path, PureWindowsPath
import re
import zipfile


SCOPE = 'release-3.1.9-single-cuda129-r2'
AUTHORIZED_SKIP = 'pymupdf_corresponding_source'
VERSIONS = {'base': '3.1.9', 'gpu': '3.1.2'}
PACKS = {
    'base': ('base-3.1.9', 'pack-base/result.json', 'f775ae926ec76660ecac36e5488e898454999d5a54bdfccd06e53c93ab903ce8'),
    'gpu': ('cuda-3.1.2-cu129', 'pack-cu129/result.json', '7ae28cc1b0df47d2ad17f20dbf53a91209b0d27816ed08410e6bdfcb563c6c85'),
}
AUDIT_NAME = 'development-trim-20261122-r1'
APPROVAL = '7342a078ae0881e5659048acfa71f409373c4974b0a0f56a009f17bfd99434e5'
PRIOR_APPROVAL = 'dc71be57f4fa41f696acb274b7721d74f6849c95377235f513cc7de4a3fbc108'
APPROVED_NOTES = {'base': '3e12ea4692011eaadff5aaab7e944589efc6c6e0b566c72cc874dc03616ea71f',
                  'gpu': 'fad8a0d3b487fe1c871e9e1b3d7dbe79754e3d9e6a23b02f43f9d4757e8366c4'}
RESTORED_VIEW = 'formal-r2-20261124'
REINSTALL = {
    'base': ('reinstall-base-native-r2', 'deee445e7f27b60179ba65868e672dade409a3ba1540c2e563e6599b66a1399d'),
    'gpu': ('reinstall-cu129', '2d46555cd5ff4a8fa453914fdc0d1933fcaa741c14d602d50b357602107b45fd'),
}
NVIDIA_RECORD = '21906d48f0674dcf4a429d75a154bc1d1ccd428450144646e794c7a641549bb6'
TERMS_RECORD = 'cf3ba0b328dbe6ce5deff48da6464b6cd9a35764861bed99f9b636175ae3c875'
PACKAGE = 'UmiOCR-data/plugins/win32_PaddleOCRv6_CUDA/'
MODELS = ['PP-LCNet_x1_0_doc_ori', 'UVDoc', 'PP-LCNet_x1_0_textline_ori', 'PP-OCRv6_medium_det', 'PP-OCRv6_medium_rec']
MANUAL = {'full_desktop_capture': 'NOT_RUN', 'manual_hdr_acceptance': 'NOT_RUN', 'mixed_monitor_hdr_sdr': 'NOT_RUN'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def requested(document, kind):
    if not isinstance(document, dict) or kind not in VERSIONS:
        return False
    current = document.get('current_source_e2e')
    return (isinstance(current, dict) and current.get('validation_scope') == SCOPE
            and document.get('artifact_kind') == kind and document.get('release_version') == VERSIONS[kind])


def case_root(staging):
    staging = staging.absolute()
    require(len(staging.parents) >= 3 and staging.name in {'base-r4', 'cu129'}
            and staging.parent.name in {'dt319', RESTORED_VIEW}
            and staging.parents[1].name == 'staging' and staging.parents[2].name == 'build',
            '本次授权只绑定原封存或独立恢复的审计输入')
    return staging.parents[2] / 'audit' / AUDIT_NAME


def exact_stage_location(staging, pack):
    original = Path(pack['inputRoot'])
    return staging.absolute() in {original, original.parent.with_name(RESTORED_VIEW) / original.name}


def evidence(root, name, digest, api):
    return api['evidence_file']({'path': str(root / name), 'sha256': digest})[0]


def sealed(root, api):
    read = api['read_json']
    approval = read(evidence(root, 'github-single-cuda-r2-approval.json', APPROVAL, api))
    prior = read(evidence(root, 'github-program-notes-approval.json', PRIOR_APPROVAL, api))
    require(approval['priorApproval']['sha256'] == PRIOR_APPROVAL
            and approval['retainedApprovedCandidates'] == ['base-3.1.9', 'cuda-3.1.2-cu129']
            and approval['withdrawnFromPublication'] == ['cuda-3.1.2-cu126']
            and approval['paddleVLNewAttachment'] is False and approval['approvedPayloadsChanged'] is False,
            'R2 批准组件或档位不符')
    notes = {r['component']: r for r in approval['approvedNotes']}
    require(set(notes) == {'base', 'cuda'} and len(approval['approvedNotes']) == 2, 'R2 正文清单不符')
    old = {r['variant']: r for r in prior['approvedCandidateBindings']}
    result = {}
    for kind, (variant, name, digest) in PACKS.items():
        component = 'base' if kind == 'base' else 'cuda'
        text = notes[component]
        require(text['sha256'] == APPROVED_NOTES[kind], '不是本次获准的 R2 正文')
        evidence(root, text['path'], text['sha256'], api)
        pack_file = evidence(root, name, digest, api)
        pack = read(pack_file)
        item = old[variant]
        require(item['packReceipt'] == name and item['packReceiptSha256'] == digest
                and pack['status'] == 'PASS' and pack['scope'] == 'LOCAL_RUNTIME_AND_SOURCE_ARCHIVES_BYTE_VERIFIED'
                and pack['component'] == component and pack['version'] == VERSIONS[kind]
                and pack['gpuTier'] == (None if kind == 'base' else 'cu129')
                and pack['archive']['sha256'] == item['runtimeSha256']
                and pack['correspondingSource']['sha256'] == item['sourceSha256'],
                '原封存包与本次批准不符')
        result[kind] = (pack_file, pack, text['sha256'])
    return result


def stage_records(pack):
    return {name: row['sha256'] for name, row in pack['stagePayload'].items()}


def expected_binding(pack, api):
    stage = stage_records(pack)
    payload = {name: digest for name, digest in stage.items()
               if name.split('/', 1)[0] not in {'source', 'LICENSES'} and name not in api['METADATA_NAMES']}
    source = {name[7:]: digest for name, digest in stage.items() if name.startswith('source/')}
    require(source and payload, '封存参考缺规范源或执行载荷')
    return {'algorithm': 'sha256-path-nul-file-sha256-lf-v1', 'payload': api['tree_binding'](payload),
            'source': api['tree_binding'](source)}


def check_test_sources(tests, pack):
    stage = stage_records(pack)
    for name, digest in tests.items():
        require(stage.get('source/' + name) == digest, '实际重装探针不对应封存源码：' + name)


def check_restore(data, packs, kinds):
    parts = data['archiveBindings']
    require(set(parts) == {'base' if kind == 'base' else 'cuda' for kind in kinds}, '重装组件不符')
    for kind in kinds:
        part = parts['base' if kind == 'base' else 'cuda']
        _, pack, _ = packs[kind]
        require(part['recordSha256'] == PACKS[kind][2]
                and part['runtimeSha256'] == pack['archive']['sha256']
                and part['correspondingSourceSha256'] == pack['correspondingSource']['sha256']
                and part['restore']['payloadVerified'] is True
                and part['restore']['files'] == len(pack['runtimePayload'])
                and all(data['finalPayload'].get(n) == d for n, d in pack['runtimePayload'].items()),
                '重装实测与本次运行/源码归档或文件字节不符')


def verify(record, kind, binding, staging, authorized, api):
    require(kind in VERSIONS and authorized and record.get('status') == 'ACCEPTED_WITH_LIMITATIONS'
            and record.get('approval_sha256') == APPROVAL and api['_same_binding'](record.get('binding'), binding),
            '缺当次批准、定向验证范围或原阶段绑定')
    root = case_root(staging)
    packs = sealed(root, api)
    _, pack, note = packs[kind]
    require(exact_stage_location(staging, pack) and api['_same_binding'](binding, expected_binding(pack, api)),
            '待核验阶段树不是已审封存程序的完整输入')
    read = api['read_json']
    runs = {}
    for checked_kind in ('base',) if kind == 'base' else ('base', 'gpu'):
        prefix, seal = REINSTALL[checked_kind]
        data = read(evidence(root, prefix + '/result.json', seal, api))
        test = read(evidence(root, prefix + '/native.json', data['nativeSmokeSha256'], api))
        evidence(root, prefix + '/exe.raw.log', test['log']['sha256'], api)
        check_restore(data, packs, ('base',) if checked_kind == 'base' else ('base', 'gpu'))
        check_test_sources(test['test_sources'], packs[checked_kind][1])
        require(data['status'] == test['status'] == 'PASS'
                and all(data.get(k) == 'NOT_RUN' for k in ('desktopCapture', 'HDR', 'mixedDisplays'))
                and test['exe_sha256'] == packs['base'][1]['runtimePayload']['Umi-OCR.exe']
                and test['root'] == data['target'] and test['shell_icons']
                and test['http_ready_before_quit'] is True and test['cli_forwarded'] is True
                and test['http_readiness']['registryFromOwnedLoopback'] is True
                and test['http_readiness']['hostPaddleNativeLoaded'] is False
                and type(test['exit_code']) is int and test['exit_code'] == 0
                and test['userConfigurationTouched'] is False, '重装 EXE / 托盘 / 回环验收不成立')
        runs[checked_kind] = {'reinstallSha256': seal, 'nativeSha256': data['nativeSmokeSha256']}
    result = {'status': 'ACCEPTED_WITH_LIMITATIONS', 'verified': True, 'publication_authorized': True,
              'validation_scope': SCOPE, 'artifact_kind': kind, 'release_version': VERSIONS[kind],
              'binding': binding, 'approval_sha256': APPROVAL, 'notes_sha256': note,
              'packSha256': PACKS[kind][2], 'runtimeArchiveSha256': pack['archive']['sha256'],
              'sourceArchiveSha256': pack['correspondingSource']['sha256'], 'reinstalled': runs,
              'manual_checks': dict(MANUAL), 'unverified_scenarios': ['截图', 'HDR', '混屏']}
    if kind == 'gpu':
        result['gpu_workflows'] = verify_workflow(root, data, test, pack, api)
        result['unverified_scenarios'].append('算力 12.0 实机')
    return result


def verify_workflow(root, data, native, pack, api):
    prefix = 'reinstall-cu129/ocr'
    read = api['read_json']
    wrapped = read(evidence(root, prefix + '/result.json', data['gpuWorkflowSha256'], api))
    workflow = read(evidence(root, prefix + '/workflow/result.json', wrapped['rawWorkflowSha256'], api))
    log_sha = '7633aa07de3817239699cc98f1638dab81262980ad5f2684b1b202168719fa65'
    text = evidence(root, prefix + '.log', log_sha, api).read_text('utf-8')
    require('OCR workflow tests passed: batch=2, PDF=2 pages, layered PDF, JXL QR, real model release,' in text
            and 'CUDA-only failure paths.' in text and not re.search(r'(?m)^(?:FAILED(?:\s|:)|FAIL:|ERROR:)', text),
            '缺真实批量、PDF、JXL 与 CUDA 失败路径的成功记录')
    check_test_sources({'tests/test_ocr_workflows.py': workflow['workflowTestSha256']}, pack)
    sources = {}
    restored = PureWindowsPath(workflow['root'])
    for name, digest in workflow['sourceSha256'].items():
        path = PureWindowsPath(name).relative_to(restored).as_posix()
        require(path.startswith(PACKAGE) and pack['runtimePayload'].get(path) == digest, '实际 GPU 执行源码或锁与终包不同')
        sources[path] = digest
    expected = {n: s for n, s in pack['runtimePayload'].items()
                if n.startswith(PACKAGE) and (n[len(PACKAGE):].endswith('.py') or n[len(PACKAGE):] in {'runtime.lock.json', 'cuda-support.json'})
                and '/' not in n[len(PACKAGE):]}
    require(sources == expected, '真实工作流没有覆盖全部插件源码和运行锁的绑定')
    worker, = workflow['workerStarts']
    session = worker['startup']['startup']
    cuda = session['cuda']
    require(data['gpuInference'] == 'PASS' and data['RTX50PhysicalDevice'] == 'NOT_RUN'
            and wrapped['status'] == workflow['status'] == 'PASS' and wrapped['sharedModuleOriginsVerified'] is True
            and wrapped['workerStarts'] == 1 and wrapped['hostPaddleImported'] is workflow['hostPaddleImported'] is False
            and workflow['sourceUnchanged'] is workflow['modelsUnchanged'] is wrapped['modelsUnchanged'] is True
            and workflow['modelsDownloaded'] is False and workflow['root'] == data['target']
            and worker['pid'] == session['pid'] and worker['pid'] != native['pid']
            and worker['startup']['ok'] is True and session['model_names'] == MODELS
            and PureWindowsPath(session['executable']).relative_to(restored).as_posix() == PACKAGE + 'UmiOCR-CudaWorker.exe'
            and re.fullmatch(r'gpu:\d+', session['device']) and cuda['device'] == session['device']
            and cuda['cuda'] == '12.9' and cuda['cudnn'] == '9.9.0' and cuda['selfTest'] == 'PASSED',
            '实测未证明 CUDA 12.9 独立 worker、模型不变与宿主隔离')
    require(set(worker['providers']) == {'libpaddle.pyd', 'common.dll', 'phi.dll'}, '缺实际加载的 CUDA 核心记录')
    for provider in worker['providers'].values():
        relative = PureWindowsPath(provider['path']).relative_to(restored).as_posix()
        require(relative.startswith(PACKAGE + 'vendor/paddle/') and pack['runtimePayload'].get(relative) == provider['sha256'],
                '实测加载的 CUDA 核心与此次归档不一致')
    return {'status': 'PASS', 'runtimeLockSha256': sources[PACKAGE + 'runtime.lock.json'],
            'sha256': wrapped['rawWorkflowSha256'], 'workflowLogSha256': log_sha, 'device': session['device'],
            'worker_boundary_verified': True, 'host_loaded_paddle': False, 'models': list(MODELS),
            'exercised_paths': ['batch OCR', 'document PDF OCR', 'layered PDF', 'JPEG XL QR', 'CUDA-only failure paths']}


def verified_receipt(current):
    if not isinstance(current, dict):
        return False
    kind = current.get('artifact_kind')
    worker = current.get('gpu_workflows')
    return (kind in VERSIONS and current.get('validation_scope') == SCOPE and current.get('release_version') == VERSIONS[kind]
            and current.get('status') == 'ACCEPTED_WITH_LIMITATIONS' and current.get('verified') is True
            and current.get('publication_authorized') is True and current.get('approval_sha256') == APPROVAL
            and current.get('notes_sha256') == APPROVED_NOTES[kind] and current.get('packSha256') == PACKS[kind][2]
            and current.get('manual_checks') == MANUAL
            and (kind != 'gpu' or isinstance(worker, dict) and worker.get('status') == 'PASS'
                 and worker.get('worker_boundary_verified') is True and worker.get('host_loaded_paddle') is False))


def cuda_terms(staging, current, api):
    require(verified_receipt(current) and current['artifact_kind'] == 'gpu', '缺此 CUDA 归档的真实验收')
    root = case_root(staging)
    read = api['read_json']
    terms = read(evidence(root, 'nvidia-cu129-payload-terms-20261124.json', NVIDIA_RECORD, api))
    saved = read(evidence(root, 'nvidia-cu129-terms-20261124/result.json', TERMS_RECORD, api))
    require(terms['archiveSha256'] == current['runtimeArchiveSha256'] and terms['packReceipt']['sha256'] == PACKS['gpu'][2]
            and terms['nvidiaBinaryMembers'] == {'dll': 16, 'otherSdkBinaryTypes': 0}
            and terms['runtimeEvidenceReusedNotRerun']['workflowSha256'] == current['gpu_workflows']['sha256']
            and terms['nvjitlinkOrigin']['verifiedExactMatchToPack'] is True,
            'NVIDIA 证据并非对应实测 CUDA 12.9 终包')
    rows = {'cuda': 'cuda-12.9.0-eula.html', 'cudnn': 'cudnn-9.9.0.52-windows-license.txt'}
    paths = {}
    for key, name in rows.items():
        require(saved[key]['filename'] == name, 'NVIDIA 原件名错误')
        paths[key] = evidence(root / 'nvidia-cu129-terms-20261124', name, saved[key]['sha256'], api)
        require(paths[key].stat().st_size == saved[key]['bytes'], 'NVIDIA 原件长度错误')
    require(saved['cuda']['url'] + '#attachment-a' == terms['cudaVersionedTerms']
            and saved['cudnn']['sha256'] == terms['cudnnOrigin']['officialArchiveLicense']['sha256'],
            '版号专属 CUDA/cuDNN 原件未绑定已核许可来源')
    pack = read(evidence(root, PACKS['gpu'][1], PACKS['gpu'][2], api))
    nvidia = {n: v for n, v in pack['runtimePayload'].items() if n.startswith(PACKAGE + 'vendor/nvidia/')
              and Path(n).suffix.lower() in {'.dll', '.lib', '.a', '.so'}}
    names = {Path(n).name: v for n, v in nvidia.items()}
    cuda_names = terms['cudaWindowsAttachmentAComparison']
    cudnn_names = terms['cudnnOrigin']['verifiedExactMatchesToPack']
    require(len(nvidia) == len(names) == 16 and all(name.endswith('.dll') for name in names)
            and set(names) == set(cuda_names) | set(cudnn_names)
            and all(names[name] == digest for name, digest in cudnn_names.items())
            and names['nvJitLink_120_0.dll'] == terms['nvjitlinkOrigin']['sha256'], '终包 NVIDIA DLL 集合或原件摘要不符')
    stage = stage_records(pack)
    require(all(stage.get(name) == digest for name, digest in nvidia.items()), 'NVIDIA 构件在完整输入与最终归档之间改动')
    build_names = {'cuda.lib', 'cudadevrt.lib', 'cudart.lib', 'cudart_static.lib'}
    build_only = {PACKAGE + 'vendor/nvidia/cuda_runtime/lib/x64/' + name for name in build_names}
    stage_nvidia = {n for n in stage if n.startswith(PACKAGE + 'vendor/nvidia/')
                    and Path(n).suffix.lower() in {'.dll', '.lib', '.a', '.so'}}
    require(stage_nvidia - set(nvidia) == build_only, '完整树含其它未解释的 NVIDIA 构件')
    require(not any(Path(n).name.casefold() in build_names for n in (*pack['runtimePayload'], *pack['sourceMaterialsPayload'])),
            '编译专用 CUDA 库实际进入了运行或源码归档')
    zip_name = PACKAGE + 'vendor.zip'
    restore_root = staging.parents[3] / 'build/tmp/sr319x/Umi-OCR'
    vendor_zip = evidence(restore_root, zip_name, pack['runtimePayload'][zip_name], api)
    require(vendor_zip.stat().st_size == pack['runtimeFileSizes'][zip_name], '最终插件 ZIP 长度变化')
    source_zip = evidence(staging, 'source-snapshot.zip', pack['sourceMaterialsPayload']['source-snapshot.zip'], api)
    for path in (vendor_zip, source_zip):
        with zipfile.ZipFile(path) as archive:
            require(not any(Path(n).name.casefold() in build_names for n in archive.namelist()),
                    '编译专用库出现在已封存内嵌 ZIP')
    return {'cuda_path': paths['cuda'], 'cudnn_path': paths['cudnn'], 'cuda_url': terms['cudaVersionedTerms'],
            'cudnn_url': terms['cudnnOrigin']['termsPage'], 'cuda_sha256': saved['cuda']['sha256'],
            'cudnn_sha256': saved['cudnn']['sha256'], 'cudnn_old_license_sha256': terms['cudnnOrigin']['existingWheelLicense']['sha256'],
            'cuda_entries': {n: v.split(' — ')[0] for n, v in cuda_names.items()}, 'nvidia_files': nvidia,
            'build_only': {name: stage[name] for name in build_only}, 'projectedVendorZipSha256': pack['runtimePayload'][zip_name]}
