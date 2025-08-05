import pydle
import toml
import openai
import asyncio
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FunBot(pydle.Client):
    def __init__(self, config):
        super().__init__(config['irc']['nickname'], realname=config['irc']['realname'], username=config['irc']['username'])
        self.config = config
        self.openai_client = openai.AsyncOpenAI(
            api_key=config['openai']['api_key'],
            base_url=config['openai']['base_url']
        )

    async def on_connect(self):
        """Join channels when connected"""
        logger.info("Connected to IRC server")
        for channel in self.config['irc']['channels']:
            await self.join(channel)

    async def on_message(self, target, source, message):
        """Handle incoming messages"""
        # Don't respond to messages from ourselves
        if source == self.config['irc']['nickname']:
            return

        # Check if the message is addressing the bot
        bot_nick = self.config['irc']['nickname']
        if message.startswith(f"{bot_nick}:") or message.startswith(f"{bot_nick},") or message.startswith(f"{bot_nick} "):
            # Remove the bot name and separator from the message
            prompt = message[len(bot_nick):].lstrip(":, ")
            if prompt:
                # Get response from OpenAI
                response = await self.get_openai_response(prompt)
                # Send response back to the channel/user
                await self.message(target, response)

    async def get_openai_response(self, prompt):
        """Get a response from OpenAI API"""
        try:
            response = await self.openai_client.chat.completions.create(
                model=self.config['openai']['model'],
                messages=[
                    {"role": "system", "content": "You are a helpful IRC bot. Keep responses concise and appropriate for IRC."},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=150,
                temperature=0.7
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error getting OpenAI response: {e}")
            return "Sorry, I encountered an error while processing your request."

async def main():
    # Load configuration from ~/.config/funbot/config.toml
    import os
    config_path = os.path.expanduser('~/.config/funbot/config.toml')
    
    # Create config directory if it doesn't exist
    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    
    # Check if config file exists, if not, copy the default one
    if not os.path.exists(config_path):
        import shutil
        default_config = 'config.toml'
        if os.path.exists(default_config):
            shutil.copy(default_config, config_path)
            print(f"Created default config at {config_path}")
        else:
            # Create a basic config if no default exists
            basic_config = """# IRC Configuration
[irc]
server = "irc.link-net.org"
port = 6697
ssl = true
nickname = "FunBot"
realname = "FunBot"
username = "funbot"
channels = ["#test"]

# OpenAI Configuration
[openai]
api_key = "your-api-key-here"
base_url = "https://api.openai.com/v1"
model = "gpt-3.5-turbo"
"""
            with open(config_path, 'w') as f:
                f.write(basic_config)
            print(f"Created basic config at {config_path}")
    
    # Load configuration
    with open(config_path, 'r') as f:
        config = toml.load(f)

    # Create and connect the bot
    bot = FunBot(config)
    await bot.connect(
        hostname=config['irc']['server'],
        port=config['irc']['port'],
        tls=config['irc']['ssl']
    )
    
    # Run the bot
    await bot.handle_forever()

if __name__ == "__main__":
    asyncio.run(main())