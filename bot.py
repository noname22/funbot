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
        # Conversation history tracking
        self.conversation_history = {}
        self.context_lines = config['openai'].get('context_lines', 10)
        # Rate limiting - last message time
        self.last_message_time = 0
        self.rate_limit = config.get('bot', {}).get('rate_limit', 1.0)  # seconds between messages
        # System message
        self.system_message = config.get('bot', {}).get('system_message', "You are a helpful IRC bot. Keep responses concise and appropriate for IRC. Respond with a maximum of a couple of paragraphs. Do not include your own name in the response.")

    async def on_connect(self):
        """Join channels when connected"""
        logger.info("Connected to IRC server")
        for channel in self.config['irc']['channels']:
            await self.join(channel)

    async def on_message(self, target, source, message):
        """Handle incoming messages"""
        # Track conversation history for each channel/private message
        if target not in self.conversation_history:
            self.conversation_history[target] = []
            
        # Add message to conversation history
        self.conversation_history[target].append({
            "role": "user" if source != self.config['irc']['nickname'] else "assistant",
            "content": f"{source}: {message}"
        })
        
        # Keep only the last N messages as defined by context_lines
        if len(self.conversation_history[target]) > self.context_lines:
            self.conversation_history[target] = self.conversation_history[target][-self.context_lines:]

        # Don't respond to messages from ourselves
        if source == self.config['irc']['nickname']:
            return

        # Check if the message is addressing the bot (primary name or alternative names)
        bot_nick = self.config['irc']['nickname']
        alternative_nicks = self.config['irc'].get('alternative_names', [])
        all_nicks = [bot_nick] + alternative_nicks
        
        addressed_to_bot = False
        prompt = ""
        
        for nick in all_nicks:
            if message.startswith(f"{nick}:") or message.startswith(f"{nick},") or message.startswith(f"{nick} "):
                # Remove the bot name and separator from the message
                prompt = message[len(nick):].lstrip(":, ")
                addressed_to_bot = True
                break
        
        if addressed_to_bot and prompt:
            # Get response from OpenAI with context
            response = await self.get_openai_response(prompt, target)
            # Remove bot name prefix if present in response
            for nick in all_nicks:
                if response.startswith(f"{nick}:") or response.startswith(f"{nick},"):
                    # Remove the bot name and separator from the response
                    response = response[len(nick):].lstrip(":, ")
                    break
            
            # Send response back to the channel/user with rate limiting
            await self.rate_limited_message(target, response)
            # Add bot's response to conversation history
            self.conversation_history[target].append({
                "role": "assistant",
                "content": f"{self.config['irc']['nickname']}: {response}"
            })
            # Keep only the last N messages as defined by context_lines
            if len(self.conversation_history[target]) > self.context_lines:
                self.conversation_history[target] = self.conversation_history[target][-self.context_lines:]

    async def rate_limited_message(self, target, message):
        """Send a message with rate limiting per line"""
        import time
        lines = message.split('\n')
        
        for i, line in enumerate(lines):
            # For each line, check rate limiting
            current_time = time.time()
            time_since_last = current_time - self.last_message_time
            
            # If not enough time has passed, wait
            if time_since_last < self.rate_limit:
                await asyncio.sleep(self.rate_limit - time_since_last)
            
            # Send the line
            await self.message(target, line)
            
            # Update last message time
            self.last_message_time = time.time()

    async def get_openai_response(self, prompt, target):
        """Get a response from OpenAI API with conversation context"""
        try:
            # Prepare messages with context
            messages = [
                {"role": "system", "content": self.system_message}
            ]
            
            # Add conversation history as context
            if target in self.conversation_history:
                messages.extend(self.conversation_history[target])
            
            # Add the current prompt
            messages.append({"role": "user", "content": prompt})
            
            response = await self.openai_client.chat.completions.create(
                model=self.config['openai']['model'],
                messages=messages,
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
# Alternative names the bot will respond to (useful when primary nickname is taken)
alternative_names = []

# OpenAI Configuration
[openai]
api_key = "your-api-key-here"
base_url = "https://api.openai.com/v1"
model = "gpt-3.5-turbo"
context_lines = 10

# Bot Configuration
[bot]
# Rate limiting (seconds between lines sent to IRC)
rate_limit = 1.0
# System message to guide the bot's behavior
system_message = "You are a helpful IRC bot. Keep responses concise and appropriate for IRC. Respond with a maximum of a couple of paragraphs. Do not include your own name in the response. Do not prefix your responses with your name and a colon."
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