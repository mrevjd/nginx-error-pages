import requests
r = requests.get('https://status.js.org/codes.json')
codes = r.json()
for key, i in codes.items():
    if not key.isdigit():          # skip the "1xx", "2xx" ... class entries
        continue
    code = int(key)
    print("Error Code: %d" % code)
    if code == 418 or code < 300 or code > 599:
        continue
    with open("templates/" + key[0] + "xx.html") as f:
        content = f.read()
    content = content.replace("$ERROR_CODE", key)
    content = content.replace("$ERROR_NAME", i["message"])
    content = content.replace("$ERROR_DESC", i["description"])
    with open(key + ".html", "w") as output_file:
        output_file.write(content)

with open("snippets/error_pages_content.conf", "w") as epc:
    for key in codes:
        if not key.isdigit():
            continue
        code = int(key)
        if code < 300 or code > 599 or code == 304:
            continue
        print("error_page %d /%d.html;" % (code, code), file=epc)

