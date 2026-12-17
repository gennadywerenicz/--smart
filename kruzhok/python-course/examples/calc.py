"""1.2 Калькулятор тока по шунту. Без платы."""
def main():
    adc=float(input("ADC 0-4095: ")); shunt=float(input("Шунт, Ом (0.001): "))
    gain=float(input("Усиление (10): "))
    if shunt<=0 or gain<=0: raise SystemExit("Шунт и усиление должны быть > 0")
    volt=adc*3.3/4095.0; current=volt/shunt/gain
    print(f"Напряжение на входе АЦП: {volt:.3f} В, ток: {current:.2f} А")
    print("Проверка: ADC=2048, шунт=0.001, усиление=10 -> около 165 А; для 16.5 А усиление должно быть 100")
if __name__=="__main__": main()
