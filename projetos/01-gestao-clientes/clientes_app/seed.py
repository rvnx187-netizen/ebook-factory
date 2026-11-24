from .database import connect, init_db


def main() -> None:
    init_db()
    with connect() as connection:
        connection.executescript(
            """
            DELETE FROM clients;
            INSERT INTO clients (name, email, phone, notes) VALUES
                ('Ana Souza', 'ana.souza@example.com', '(11) 99999-1000', 'Cliente de demonstração'),
                ('Bruno Lima', 'bruno.lima@example.com', '(21) 98888-2000', 'Prefere contato por WhatsApp'),
                ('Carla Mendes', 'carla.mendes@example.com', '(31) 97777-3000', 'Solicitou orçamento');
            """
        )
    print("Banco de demonstração preenchido com 3 clientes fictícios.")


if __name__ == "__main__":
    main()
