#!/usr/bin/env python3
"""
校园网自动认证脚本 - 中国联通WLAN Portal
连接校园网WiFi后运行此脚本自动完成认证。

仅使用 Python 标准库，无需安装任何第三方依赖（无需 requests）。
配置: 修改下方 USERNAME 和 PASSWORD 即可
"""

import http.client
import http.cookiejar
import json
import platform
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

# ===== 配置 =====
USERNAME = "051005240698"
PASSWORD = "240698"
# ================

PORTAL_HOST = "http://58.240.51.118"


def make_opener(source_ip):
    """构建 urllib opener: 绑定源 IP、跳过系统代理、自动管理 Cookie"""
    source_address = (source_ip, 0)

    class BoundHTTPConnection(http.client.HTTPConnection):
        """强制 socket 绑定到指定 IP，确保流量从指定网卡发出"""

        def __init__(self, *args, **kwargs):
            kwargs.setdefault("source_address", source_address)
            super().__init__(*args, **kwargs)

    class BoundHTTPSConnection(http.client.HTTPSConnection):
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("source_address", source_address)
            super().__init__(*args, **kwargs)

    class BoundHTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(BoundHTTPConnection, req)

    class BoundHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(BoundHTTPSConnection, req)

    cookie_jar = http.cookiejar.CookieJar()
    # ProxyHandler({}) 等价于 requests 的 trust_env = False，跳过系统代理直连
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        BoundHTTPHandler,
        BoundHTTPSHandler,
        urllib.request.HTTPCookieProcessor(cookie_jar),
    )


def read_text(resp):
    """按响应声明的字符集解码，缺省按 gb2312（Portal 常见编码）"""
    charset = resp.headers.get_content_charset() or "gb2312"
    try:
        return resp.read().decode(charset, errors="replace")
    except LookupError:
        return resp.read().decode("gb2312", errors="replace")


def http_get(opener, url, user_agent, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    with opener.open(req, timeout=timeout) as resp:
        return read_text(resp)


def http_post(opener, url, data, user_agent, timeout=15):
    body = urllib.parse.urlencode(data).encode("ascii")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": user_agent,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        return read_text(resp)


def get_wlan_ip_linux():
    """Linux: 通过 ip -j addr 获取 WiFi 接口的 IPv4 地址"""
    # 常见的 Linux WiFi 接口名
    wifi_names = ["wlan0", "wlp2s0", "wlp3s0", "wlx", "wlan1"]
    try:
        result = subprocess.run(
            ["ip", "-j", "addr"], capture_output=True, text=True, check=True
        )
        interfaces = json.loads(result.stdout)
        # 优先匹配常见 WiFi 接口名
        for iface in interfaces:
            if iface["ifname"] in wifi_names or iface["ifname"].startswith("wl"):
                for addr in iface.get("addr_info", []):
                    if addr["family"] == "inet":
                        return addr["local"]
        # 回退：返回第一个非 lo 且有 IPv4 的接口
        for iface in interfaces:
            if iface["ifname"] == "lo":
                continue
            for addr in iface.get("addr_info", []):
                if addr["family"] == "inet":
                    return addr["local"]
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError):
        pass
    return None


def get_wlan_ip_windows():
    """Windows: 通过 netsh / ipconfig 获取 WiFi 接口的 IPv4 地址"""
    # 方案1: 使用 PowerShell (最可靠)
    try:
        ps_cmd = (
            "powershell -NoProfile -Command "
            '"Get-NetIPAddress -AddressFamily IPv4 | '
            "Where-Object {$_.InterfaceAlias -like '*Wi*' -or $_.InterfaceAlias -like '*WLAN*' -or $_.InterfaceAlias -like '*无线*'} | "
            'Select-Object -First 1 -ExpandProperty IPAddress"'
        )
        result = subprocess.run(
            ps_cmd, capture_output=True, text=True, shell=True, timeout=10
        )
        ip = result.stdout.strip()
        if ip:
            return ip
    except (
        subprocess.CalledProcessError,
        FileNotFoundError,
        subprocess.TimeoutExpired,
    ):
        pass

    # 方案2: 解析 ipconfig 输出，查找无线适配器
    try:
        result = subprocess.run(
            ["ipconfig"], capture_output=True, text=True, timeout=10
        )
        # 匹配无线适配器段落中的 IPv4 地址
        in_wireless = False
        for line in result.stdout.splitlines():
            # Windows 中文/英文无线适配器标识
            if (
                "无线" in line
                or "Wireless" in line
                or "Wi-Fi" in line
                or "WLAN" in line
            ):
                in_wireless = True
                continue
            if in_wireless and "IPv4" in line:
                match = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
                if match:
                    return match.group(1)
            # 遇到空行或新适配器段落则重置
            if in_wireless and line.strip() == "":
                in_wireless = False
    except (
        subprocess.CalledProcessError,
        FileNotFoundError,
        subprocess.TimeoutExpired,
    ):
        pass

    # 方案3: 通过 socket 连接获取默认路由使用的 IP（最后手段）
    return get_wlan_ip_fallback()


def get_wlan_ip_fallback():
    """通用回退方案: 通过 UDP socket 获取本机出口 IP"""
    try:
        # 创建一个 UDP socket 并"连接"到 Portal（不实际发送数据）
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(3)
        s.connect(("58.240.51.118", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except (OSError, socket.error):
        pass
    return None


def get_wlan_ip():
    """跨平台获取 WiFi 接口的 IPv4 地址"""
    system = platform.system()

    if system == "Linux":
        ip = get_wlan_ip_linux()
    elif system == "Windows":
        ip = get_wlan_ip_windows()
    else:
        ip = get_wlan_ip_fallback()

    if ip:
        return ip

    print("错误: 未找到 WiFi 接口的 IPv4 地址，请确认已连接校园WiFi")
    print("提示: 可尝试手动指定 IP 地址，修改脚本中的 WLAN_IP 变量")
    sys.exit(1)


def main():
    wlan_ip = get_wlan_ip()
    print(f"WiFi IP: {wlan_ip}")

    opener = make_opener(wlan_ip)

    # 动态生成 User-Agent
    os_name = platform.system()
    if os_name == "Windows":
        ua_os = "Windows NT 10.0; Win64; x64"
    elif os_name == "Darwin":
        ua_os = "Macintosh; Intel Mac OS X 10_15_7"
    else:
        ua_os = "X11; Linux x86_64"
    user_agent = f"Mozilla/5.0 ({ua_os}) AppleWebKit/537.36"

    # 第一步: 访问 portal 页面，从 frame src 获取初始 paramStr
    portal_url = f"{PORTAL_HOST}/?wlanuserip={wlan_ip}&basname=&ssid=school"
    print("[1/3] 获取认证参数...")
    page = http_get(opener, portal_url, user_agent)

    initial_match = re.search(r'paramStr=([^"&\s]+)', page)
    if not initial_match:
        print("错误: 未找到认证参数 paramStr")
        sys.exit(1)

    initial_param = initial_match.group(1)

    # 第二步: 访问 index.jsp，获取 JSESSIONID 和新的 paramStr
    print("[2/3] 获取登录表单...")
    index_url = f"{PORTAL_HOST}/style/school/index.jsp?paramStr={initial_param}"
    form_page = http_get(opener, index_url, user_agent)

    # 从隐藏表单中提取最新的 paramStr (与 frame src 中的不同)
    match = re.search(r'name="paramStr"\s+id="paramStr"\s+value="([^"]+)"', form_page)
    if not match:
        print("错误: 未在登录表单中找到 paramStr")
        sys.exit(1)

    param_str = match.group(1)

    # 第三步: 提交认证
    auth_url = f"{PORTAL_HOST}/authServlet"
    form_data = {
        "province": "wlan.js.chinaunicom.cn",
        "paramStr": param_str,
        "gdyh": "prov",
        "shortname": "",
        "UserName": USERNAME,
        "PassWord": PASSWORD,
    }

    print(f"[3/3] 提交认证 (账号: {USERNAME})...")
    text = http_post(opener, auth_url, form_data, user_agent)

    if "断开" in text:
        print("认证成功! WiFi 已连接。")
    elif "失败" in text or "fail" in text.lower():
        print("认证失败，请检查账号密码是否正确。")
    elif "请输入密码" in text or "请输入账号" in text or "请输入帐户" in text:
        print("认证失败，回到了登录页面，请检查账号密码。")
    else:
        print("认证完成，请检查网络连接是否正常。")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        print(f"错误: 服务器返回 HTTP {exc.code}")
        sys.exit(1)
    except urllib.error.URLError as exc:
        print(f"错误: 无法连接认证服务器 ({exc.reason})")
        sys.exit(1)
