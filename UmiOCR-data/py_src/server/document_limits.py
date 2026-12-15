"""HTTP document limits. Request overrides never change the application's defaults."""
MIB = 1024 ** 2
TRANSFER_DEFAULTS = {"uploadMiB": 2048, "downloadMiB": 2048}
MAX_INTEGER = 2147483647


def number(name, value, minimum=1, maximum=MAX_INTEGER):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} 必须是 {minimum} 到 {maximum} 之间的整数。")
    return value


def configure(key, value):
    if key not in TRANSFER_DEFAULTS:
        raise ValueError(key)
    TRANSFER_DEFAULTS[key] = number(key, value)


def transfers(data):
    # Two independent ceilings for the file part and the returned document/resources.
    defaults = TRANSFER_DEFAULTS.copy()
    def ceiling(key):
        return number(key, data.get(key, defaults[key]), maximum=defaults[key]) * MIB
    return ceiling("uploadMiB"), ceiling("downloadMiB")


def parse_upload(request):
    """Use the bundled Bottle parser with the server's disk limit for these two routes only.

    Parsing wsgi.input directly avoids spooling the entire multipart body twice.
    Keep Bottle's normal files/forms accessors, including legacy backendId.
    """
    from bottle import BaseRequest, FileUpload, FormsDict, HTTPResponse, _MultipartParser, _parse_http_header

    header = request.environ.get("CONTENT_TYPE", "")
    if not header.lower().startswith("multipart/"):
        raise HTTPResponse("Expected multipart/form-data.", status=400)
    _, options = _parse_http_header(header)[0]
    size = request.content_length
    ceiling = transfers({})[0] + BaseRequest.MEMFILE_MAX
    if size > ceiling:
        raise HTTPResponse("Document upload exceeds server limit.", status=413)
    if not options.get("boundary"):
        raise HTTPResponse("Missing multipart boundary.", status=400)
    # Bottle decodes chunked bodies. Do not read an unbounded stream without a length.
    if size < 0 and not request.chunked:
        raise HTTPResponse("Missing Content-Length.", status=411)
    stream = request.body if request.chunked else request.environ["wsgi.input"]
    parser = _MultipartParser(stream, options["boundary"], size, disk_limit=ceiling,
                              mem_limit=BaseRequest.MEMFILE_MAX, memfile_limit=BaseRequest.MEMFILE_MAX,
                              charset=options.get("charset", "utf8"))
    post = FormsDict()
    post.recode_unicode = False
    request.environ["bottle.request.post"] = post
    for part in parser.parse():
        if part.filename and part.name == "file" and "file" not in post:
            request.environ["umi.upload"] = part.file
            post[part.name] = FileUpload(part.file, part.name, part.filename, part.headerlist)
        else:
            try:
                if part.filename or not part.is_buffered() or part.name == "file":
                    raise HTTPResponse("Expected one document file.", status=400)
                post[part.name] = part.value
            finally:
                part.close()


def copy_upload(source, target, limit):
    size = 0
    while chunk := source.read(min(MIB, limit - size + 1)):
        size += len(chunk)
        if size > limit:
            raise ValueError(f"HTTP_UPLOAD_LIMIT：文件超过 {limit // MIB} MiB。")
        target.write(chunk)
    if not size:
        raise ValueError("上传文件为空。")
    return size
