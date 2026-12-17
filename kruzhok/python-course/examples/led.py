"""1.1/3.2 Пульт светодиода. Ждёт OK/ERR от МК, не висит вечно."""
import argparse
from common import add_port_args, open_serial, read_line
def cmd(ser,text):
    ser.reset_input_buffer(); ser.write((text+"\n").encode())
    ans=read_line(ser); print("Ответ МК:", ans or "нет ответа за 1 с (порт, TX/RX, прошивка?)")
def main():
    p=argparse.ArgumentParser(); add_port_args(p); ser=open_serial(p.parse_args())
    while True:
        c=input("1-вкл 0-выкл q-выход: ").strip()
        if c=="1": cmd(ser,"LED_ON")
        elif c=="0": cmd(ser,"LED_OFF")
        elif c=="q": break
if __name__=="__main__": main()
