# main.py
"""
Dispatcher principal para los módulos integrados.
Uso:
    python main.py <modulo> [args]
Opciones de <modulo>:
    dlcova
    espirometria
    volsp
"""
import sys
import subprocess

def main():
    if len(sys.argv) < 2:
        print("Uso: python main.py <modulo> [args]")
        sys.exit(1)
    modulo = sys.argv[1]
    args = sys.argv[2:]
    if modulo == "dlcova":
        subprocess.run([sys.executable, "dlcova/main_dlcova.py"] + args)
    elif modulo == "espirometria":
        subprocess.run([sys.executable, "espirometria/main_espirometria.py"] + args)
    elif modulo == "volsp":
        subprocess.run([sys.executable, "volsp/main_volsp.py"] + args)
    else:
        print(f"Módulo desconocido: {modulo}")
        sys.exit(1)

if __name__ == "__main__":
    main()
