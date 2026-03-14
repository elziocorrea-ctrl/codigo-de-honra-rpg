import argparse

from rpg_usuarios import ajustar_honorarios, ganhar_xp, listar_perfis, obter_perfil


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ferramentas de gerenciamento de perfis do Código de Honra."
    )

    subparsers = parser.add_subparsers(dest="comando", required=True)

    # ganhar_xp <id> <xp>
    ganhar_xp_parser = subparsers.add_parser(
        "ganhar_xp", help="Concede XP para um usuário."
    )
    ganhar_xp_parser.add_argument("id", type=int, help="ID do usuário.")
    ganhar_xp_parser.add_argument("xp", type=int, help="Quantidade de XP a ganhar.")

    # ajustar_honorarios <id> <valor>
    ajustar_honorarios_parser = subparsers.add_parser(
        "ajustar_honorarios",
        help="Ajusta honorários de um usuário (valor positivo para ganhar, negativo para gastar).",
    )
    ajustar_honorarios_parser.add_argument("id", type=int, help="ID do usuário.")
    ajustar_honorarios_parser.add_argument(
        "valor", type=int, help="Valor a ajustar (positivo ou negativo)."
    )

    # mostrar_perfil <id>
    mostrar_perfil_parser = subparsers.add_parser(
        "mostrar_perfil", help="Mostra o perfil completo de um usuário."
    )
    mostrar_perfil_parser.add_argument("id", type=int, help="ID do usuário.")

    # listar_perfis
    subparsers.add_parser("listar_perfis", help="Lista todos os perfis.")

    args = parser.parse_args()

    if args.comando == "ganhar_xp":
        ganhar_xp(args.id, args.xp)
    elif args.comando == "ajustar_honorarios":
        ajustar_honorarios(args.id, args.valor)
    elif args.comando == "mostrar_perfil":
        obter_perfil(args.id)
    elif args.comando == "listar_perfis":
        listar_perfis()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

