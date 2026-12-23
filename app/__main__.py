from app.servidor import preparar, servir

estado = preparar()
servidor = servir(estado)

if __name__ == "__main__":
    print("BipaAR 2.0 em http://localhost:5000")
    if estado.senha_inicial:
        print("Primeiro acesso criado.")
        print("Login: admin")
        print("Senha: " + estado.senha_inicial)
        print("A senha também ficou em data/senha_inicial.txt. Troque-a depois de entrar.")
    servidor.serve_forever()
