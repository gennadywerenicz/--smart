"""2.1 МК шлёт JSON построчно, Python читает."""
import argparse,json
from common import add_port_args, open_serial, read_line
def main():
    p=argparse.ArgumentParser(); add_port_args(p); ser=open_serial(p.parse_args())
    while True:
        line=read_line(ser)
        if line is None: continue
        try:
            d=json.loads(line); print(f"Ток: {float(d['i']):.2f} А, темп: {d['t']} C")
        except (ValueError,KeyError,TypeError):
            print("Мусор, не JSON:",repr(line))
if __name__=="__main__": main()
