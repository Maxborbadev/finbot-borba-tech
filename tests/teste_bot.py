"""Cliente manual para probar o bot localmente."""
import requests


def main():
    while True:
        try:
            texto = input("Mensagem (Ctrl+C para sair): ")
            resposta = requests.post(
                "http://127.0.0.1:5000/mensagem",
                json={"telefone": "22219", "texto": texto}, timeout=30,
            )
            resposta.raise_for_status()
            print("Bot:", resposta.json()["resposta"])
        except requests.RequestException as erro:
            print("Falha na conexão:", erro)
        except (KeyboardInterrupt, EOFError):
            break


if __name__ == "__main__":
    main()
