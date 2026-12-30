import threading
from http.server import ThreadingHTTPServer
from app.servidor import criar_handler, preparar, servir

estado = preparar()

if __name__ == "__main__":
    servidor_https = servir(estado)
    servidor_http_pc = ThreadingHTTPServer(("127.0.0.1", 5001), criar_handler(estado))
    threading.Thread(target=servidor_http_pc.serve_forever, daemon=True).start()
    print("BipaAR 2.0 (PC HTTP):       http://127.0.0.1:5001/login")
    print("BipaAR 2.0 (Celular HTTPS): https://10.128.3.208:5000/login")
    if estado.senha_inicial:
        print("Primeiro acesso criado.")
        print("Login: admin")
        print("Senha: " + estado.senha_inicial)
        print("A senha também ficou em data/senha_inicial.txt. Troque-a depois de entrar.")
    servidor_https.serve_forever()
