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
        if message.startswith(f"{bot_nick}:") or message.startswith(f"{bot_nick},"):
            # Remove the bot name and colon/comma from the message
            prompt = message[len(bot_nick) + 1:].strip()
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
    # Load configuration
    with open('config.toml', 'r') as f:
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