# 让 Python 使用系统证书库（macOS Keychain / Windows CertStore / Linux ca-certificates），
# 避开本地代理 (Clash/Surge MitM 模式、企业 Zscaler 等) 重签证书导致的 SSL 校验失败。
# 必须在任何 httpx/requests/ssl 模块被使用前注入，所以放在 app 包顶层。
try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass
