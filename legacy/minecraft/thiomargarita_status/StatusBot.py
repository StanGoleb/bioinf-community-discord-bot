import numpy as np
import os
import discord
from discord.ext import tasks, commands
from discord.ext.commands import Bot
from dotenv import load_dotenv
from mcrcon import MCRcon
from asyncio import gather
from nbt import nbt

load_dotenv('tokens.env')

DIS_TOKEN = os.getenv('DISCORD_TOKEN')
SERVER_STATUS_CHANNEL = int(os.getenv('SERVER_STATUS_CHANNEL_ID'))
PLAYER_COUNT_CHANNEL = int(os.getenv('PLAYER_COUNT_CHANNEL_ID'))
CATEGORY_CHANNEL = int(os.getenv('SERWER_MC_CATEGORY_ID'))

RCON_PASS = os.getenv('SERVER_RCON_PASS')
SERVER_IP = os.getenv('SERVER_IP')
SCOREBOARD_PATH = os.getenv('SCOREBOARD_FILE_PATH')
times_of_day = ['🌞', '🌛']
weathers = ['🌈', '☔']

client = discord.Client()
try:
    mc_server = MCRcon(SERVER_IP, RCON_PASS)
    mc_server.connect()
except WindowsError:
    players_online, players_max = '0', '0'
    response_list = False

@client.event
async def on_ready():
    print(f'{client.user} podłączył się do Discord!')
    global count
    count = 0
    server_stats.start()

@tasks.loop(seconds=20)
async def server_stats():
    # await client.wait_until_ready()
    players_online, players_max, response_time, response_list = 0, 20, 0, True
    try:
        response_list = mc_server.command('/list').split(' ')
        response_time = mc_server.command('/time query daytime').split(' ')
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
        scoreboard = nbt.NBTFile(SCOREBOARD_PATH, 'rb')
        await client.wait_until_ready()
        
        server_status = 'Online ⚡' if response_list else 'Offline ❄'
        online_status = client.get_channel(SERVER_STATUS_CHANNEL)
        await online_status.edit(name=f'status: {server_status}')
        
        player_count = client.get_channel(PLAYER_COUNT_CHANNEL)
        await player_count.edit(name=f'📈gracze-online: {players_online}/{players_max}')
        # print(response_time)
        time = times_of_day[int(int(response_time[-1])/12000)]
        # print(int(int(response_time[-1])/12000))
        # print(str(scoreboard['data']['PlayerScores'][1]['Score']))
        weather = weathers[int(int(str(scoreboard['data']['PlayerScores'][1]['Score']))/2)]
        category_channel = client.get_channel(CATEGORY_CHANNEL)
        await category_channel.edit(name=f'SERWER MC {time} {weather}')

        global count
        count +=1
        print(count)

@server_stats.before_loop
async def before_server_stats():
    await client.wait_until_ready()
    print('before loop1')

@server_stats.after_loop
async def after_server_stats():
    mc_server.disconnect()
    print('out of loop')


client.run(DIS_TOKEN, reconnect=True)
