"""4.2 Автотест: команда, ожидание OK, FAIL по таймауту. Только светодиод/стенд."""
import argparse,time
from common import add_port_args, open_serial, read_line
def check(ser,cmd):
    ser.reset_input_buffer(); ser.write((cmd+"\n").encode())
    ans=read_line(ser); ok=(ans=="OK"); print(cmd,ans or "нет ответа","OK" if ok else "FAIL"); return ok
def main():
    p=argparse.ArgumentParser(); add_port_args(p); p.add_argument("--cycles",type=int,default=10)
    a=p.parse_args(); ser=open_serial(a); passed=0
    for _ in range(a.cycles):
        passed+=check(ser,"LED_ON"); time.sleep(0.2)
        passed+=check(ser,"LED_OFF"); time.sleep(0.2)
    print(f"Итог: {passed}/{a.cycles*2}")
if __name__=="__main__": main()
