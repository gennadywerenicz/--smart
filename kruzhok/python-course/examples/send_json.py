"""2.2 Python шлёт JSON-команду, МК отвечает OK/ERR."""
import argparse,json
from common import add_port_args, open_serial, read_line
def main():
    p=argparse.ArgumentParser(); add_port_args(p); a=p.parse_args(); ser=open_serial(a)
    for val in (1,0):
        ser.reset_input_buffer()
        ser.write((json.dumps({"cmd":"led","val":val})+"\n").encode())
        print(val,"->",read_line(ser) or "нет ответа")
if __name__=="__main__": main()
