#!/usr/bin/env python3
import socket, struct, argparse, sys
def create_packet(req_id, req_type, payload):
    p = payload.encode('utf-8')
    return struct.pack('<ii', len(p) + 10, req_id) + struct.pack('<i', req_type) + p + b'\x00\x00'
def read_packet(sock):
    l_raw = sock.recv(4)
    if not l_raw: return None, None, None
    l = struct.unpack('<i', l_raw)[0]
    d = sock.recv(l)
    return struct.unpack('<ii', d[:8]) + (d[8:-2].decode('utf-8'),)
def run(host, port, pw, cmd):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((host, port))
        s.sendall(create_packet(1, 3, pw))
        if read_packet(s)[0] == -1: sys.exit(1)
        s.sendall(create_packet(2, 2, cmd))
        print(read_packet(s)[2])
if __name__ == "__main__":
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("-H", "--host", dest="host")
    p.add_argument("-h", "--hostname", dest="host")
    p.add_argument("-p", "--port", type=int)
    p.add_argument("-pw", "--password")
    p.add_argument("cmd", nargs="+")
    a = p.parse_args()
    run(a.host or "127.0.0.1", a.port, a.password, " ".join(a.cmd))