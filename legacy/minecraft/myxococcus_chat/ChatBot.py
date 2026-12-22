import os
import time
import asyncio
import discord
from dotenv import load_dotenv
from discord.ext import commands
from mcrcon import MCRcon

load_dotenv('tokens.env')
DIS_TOKEN = os.getenv('DISCORD_TOKEN')
CHAT_CHANNEL_ID = int(os.getenv('SERVER_CHAT_CHANNEL_ID'))
CHAT_BOT_ID=int(os.getenv('BOT_ID'))

INTENTS = discord.Intents.default()
INTENTS.messages = True

MC_CHAT_LOG_FILE = os.getenv('MC_CHAT_LOG_FILE_PATH')
RCON_PASS = os.getenv('SERVER_RCON_PASS')
SERVER_IP = os.getenv('SERVER_IP')

client = discord.Client(intents=INTENTS)

@client.event
async def on_ready():
	async def follow(thefile):
		thefile.seek(0,2)
		while True:
			line = thefile.readline()
			if not line:
				await asyncio.sleep(0.3)
				continue
			yield line 

	async def read_mc_chat():
		print(f'{client.user} podłączył się do Discord!')
		await client.wait_until_ready()
		chat_channel = client.get_channel(CHAT_CHANNEL_ID)
		logfile = open(MC_CHAT_LOG_FILE, 'r', encoding='utf-8')
		loglines = follow(logfile)
		async for line in follow(logfile):
			if '[Server thread/INFO]: <' in line and '<Rcon>' not in line:
				splitted = line.split(' ')
				server_output = f"{splitted[3][1:-1]}: {' '.join(splitted[4:])}"
				await chat_channel.send(server_output)
	await read_mc_chat()
@client.event
async def on_message(message):
	if message.channel.id == CHAT_CHANNEL_ID and message.author.id!=CHAT_BOT_ID:
		with MCRcon(SERVER_IP, RCON_PASS) as mc_server:
			mc_server.command(f"/tellraw @a \"[{str(message.author).partition('#')[0]}] {message.content}\"")
		print(message.content)

client.run(DIS_TOKEN, reconnect=True)
