import tempfile, data
with tempfile.TemporaryDirectory() as d:
    assert data.has_data(d) is False
    for fn in (lambda:data.has_data(None),lambda:data.has_data(""),lambda:data.has_data(123),
               lambda:data.download(d,url="file:///etc"),lambda:data.download(d,url="ftp://x/y"),
               lambda:data.download(d,url=""),lambda:data.download(123),
               lambda:data.download(d,url="https://example.com/x",force="yes"),
               lambda:data.ensure_data(123)):
        try: fn(); raise AssertionError(fn)
        except ValueError: pass
print("ok")
