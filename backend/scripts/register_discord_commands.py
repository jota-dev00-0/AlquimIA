"""Register the three AlquimIA application commands using the bot token."""
import os
import httpx

application = os.environ['DISCORD_APPLICATION_ID']
commands = [
    {'name': 'resumo', 'description': 'Mostrar tarefas de hoje'},
    {'name': 'capacidade', 'description': 'Mostrar capacidade diária'},
    {'name': 'perguntar', 'description': 'Consultar o agente', 'options': [
        {'type': 3, 'name': 'texto', 'description': 'Sua pergunta', 'required': True, 'max_length': 2000}]}
]
response = httpx.put(f'https://discord.com/api/v10/applications/{application}/commands',
    headers={'Authorization': 'Bot '+os.environ['DISCORD_BOT_TOKEN']}, json=commands, timeout=30)
response.raise_for_status()
print('Comandos registrados.')
