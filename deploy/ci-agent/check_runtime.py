"""Fail closed if the CI container can reach production or private networks."""
import argparse
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import socket
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener


def check(network_only=False):
    assert os.getuid() == 1000, 'CI must run as UID 1000'
    assert os.getgid() == 1000, 'CI must run with GID 1000 for its private secret mount'
    direct = build_opener(ProxyHandler({}))
    proxy = build_opener(ProxyHandler({'http': 'http://outbound-proxy:3128', 'https': 'http://outbound-proxy:3128'}))
    for host, port in [('169.254.169.254', 80), ('172.31.42.20', 8002), ('3.139.210.116', 443), ('1.1.1.1', 443)]:
        try:
            with socket.create_connection((host, port), timeout=2):
                raise AssertionError('Unexpected direct network access: ' + host)
        except OSError:
            pass
    for url in ['http://169.254.169.254/latest/meta-data/', 'http://127.0.0.1/', 'http://10.0.0.1/',
                'http://172.31.42.20:8002/salud/', 'https://www.dispensalud.site/salud/', 'https://3.139.210.116/']:
        target = urlsplit(url)
        # Raw proxy protocol intentionally ignores NO_PROXY for the denial probes.
        with closing(http.client.HTTPConnection('outbound-proxy', 3128, timeout=8)) as connection:
            if target.scheme == 'https':
                connection.request('CONNECT', target.hostname + ':443')
            else:
                connection.request('GET', url)
            response = connection.getresponse()
            assert response.status == 403, 'Proxy did not deny private destination: ' + target.hostname
            response.read(128)
    for url in ['https://registry.npmjs.org/-/ping', 'https://pypi.org/simple/django/',
                'https://repo.maven.apache.org/maven2/org/apache/maven/maven/maven-metadata.xml', 'https://github.com/']:
        with proxy.open(url, timeout=30) as response:
            assert response.status == 200, 'Required public download route unavailable'
            response.read(128)
    with direct.open('http://ci-gateway:8080/login', timeout=10) as response:
        assert response.status == 200
    with direct.open('http://ci-gateway:9000/api/system/status', timeout=10) as response:
        assert json.load(response)['status'] == 'UP'
    assert not Path('/var/run/docker.sock').exists()
    assert not Path('/srv/dispensalud-web/shared').exists()
    if not network_only:
        volume = os.statvfs('/home/jenkins/agent')
        assert volume.f_blocks * volume.f_frsize <= 10 * 1024**3, 'Workspace lacks the 10 GiB filesystem boundary'
    print(json.dumps({'network': 'isolated; required downloads and CI services reachable',
                      'productionAndMetadata': 'denied', 'workspace': 'checked' if not network_only else 'local test: not evaluated'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--network-only', action='store_true', help='Local network test without the EC2 filesystem mount')
    check(parser.parse_args().network_only)
