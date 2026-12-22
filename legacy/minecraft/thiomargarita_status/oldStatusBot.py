import os
import discord
from discord.ext import tasks, commands
from discord.ext.commands import Bot
from dotenv import load_dotenv
from mcrcon import MCRcon as mcr


load_dotenv('tokens.env')
DIS_TOKEN = os.getenv('DISCORD_TOKEN')
RCON_PASS = os.getenv('SERVER_RCON_PASS')
SERVER_IP = os.getenv('SERVER_IP')

SERVER_STATUS_CHANNEL = int(os.getenv('SERVER_STATUS_CHANNEL_ID'))
PLAYER_COUNT_CHANNEL = int(os.getenv('PLAYER_COUNT_CHANNEL_ID'))
client = discord.Client()

@client.event
async def on_ready():
    print(f'{client.user} podłączył się do Discord!')
    global count
    count = 0
    server_stats.start()


@tasks.loop(seconds=20)
async def server_stats():
    # await client.wait_until_ready()
    response_host = os.popen(f'ping {SERVER_IP}').read()    
    host_status = 'Online' if 'Received = 4' in response_host else 'Offline'
    
    try:
    	with mcr(SERVER_IP, RCON_PASS) as mc_server:
    		response_list = mc_server.command('/list').split(' ')
    except WindowsError:
        print('Server Down')
        players_online, players_max = '0', '0'
        response_list = False
    else:
        players_online = response_list[2]
        players_max = response_list[7]
    finally:
        # if players_online != '0':
        #     players_names = response_list[10:]
        await client.wait_until_ready()
        server_status = 'Online ⚡' if response_list else 'Offline ❄'
        online_status = client.get_channel(SERVER_STATUS_CHANNEL)
        await online_status.edit(name=f'status: {server_status}')
        player_count = client.get_channel(PLAYER_COUNT_CHANNEL)
        await player_count.edit(name=f'📈gracze-online: {players_online}/{players_max}')
        global count
        count +=1
        print(count)

@server_stats.before_loop
async def before_server_stats():
    await client.wait_until_ready()
    print('before loop')

@server_stats.after_loop
async def after_server_stats():
    print('out of loop')

client.run(DIS_TOKEN, reconnect=True)
