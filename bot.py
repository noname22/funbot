import pydle
import toml
import openai
import asyncio
import logging
import json

# Set up logging
logging.basicConfig(level=logging.DEBUG)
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
        # Maximum line length in bytes
        self.max_line_length = config.get('bot', {}).get('max_line_length', 400)
        # System message
        self.system_message = config.get('bot', {}).get('system_message', "You are a helpful IRC bot. Keep responses concise and appropriate for IRC. Respond with a maximum of a couple of paragraphs. Do not include your own name in the response. Do not prefix your responses with your name and a colon. You have access to a web search tool that you can use to look up current information when needed.")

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

    async def web_search(self, query):
        """Perform a web search using DuckDuckGo"""
        try:
            from ddgs import DDGS
            logger.info(f"Performing web search for query: {query}")
            with DDGS() as ddgs:
                results = ddgs.text(query, max_results=5)
                formatted_results = []
                for result in results:
                    formatted_results.append({
                        "title": result.get("title", ""),
                        "url": result.get("href", ""),
                        "snippet": result.get("body", "")
                    })
                logger.info(f"Web search returned {len(formatted_results)} results")
                return formatted_results
        except Exception as e:
            logger.error(f"Error performing web search: {e}")
            return [{"error": f"Search failed: {str(e)}"}]

    async def rate_limited_message(self, target, message):
        """Send a message with rate limiting per line and length limiting"""
        import time
        lines = message.split('\n')
        
        for line in lines:
            # Split line into chunks if it's too long (configurable max bytes)
            chunks = self._split_line_into_chunks(line, self.max_line_length)
            
            for chunk in chunks:
                # For each chunk, check rate limiting
                current_time = time.time()
                time_since_last = current_time - self.last_message_time
                
                # If not enough time has passed, wait
                if time_since_last < self.rate_limit:
                    await asyncio.sleep(self.rate_limit - time_since_last)
                
                # Send the chunk
                await self.message(target, chunk)
                
                # Update last message time
                self.last_message_time = time.time()
    
    def _split_line_into_chunks(self, line, max_bytes):
        """Split a line into chunks that don't exceed max_bytes when encoded as UTF-8"""
        if len(line.encode('utf-8')) <= max_bytes:
            return [line]
        
        chunks = []
        current_chunk = ""
        
        for char in line:
            # Check if adding this character would exceed the limit
            test_chunk = current_chunk + char
            if len(test_chunk.encode('utf-8')) > max_bytes:
                # If current_chunk is empty, we have a single character that's too big
                # This shouldn't happen with normal text, but let's handle it
                if not current_chunk:
                    # Force split the character (this will likely break it)
                    chunks.append(char)
                    continue
                else:
                    # Add the current chunk to chunks and start a new one
                    chunks.append(current_chunk)
                    current_chunk = char
            else:
                current_chunk = test_chunk
        
        # Don't forget the last chunk
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks

    async def get_openai_response(self, prompt, target):
        """Get a response from OpenAI API with conversation context and tool calling"""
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
            
            # Define tools available to the model
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "description": "Search the web for information",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {
                                    "type": "string",
                                    "description": "The search query"
                                }
                            },
                            "required": ["query"]
                        }
                    }
                }
            ]
            
            # Initial API call
            response = await self.openai_client.chat.completions.create(
                model=self.config['openai']['model'],
                messages=messages,
                tools=tools,
                tool_choice="auto",
                max_tokens=300,
                temperature=0.7
            )
            
            # Process responses, including potential tool calls
            while response.choices[0].finish_reason == "tool_calls":
                choice = response.choices[0]
                
                # Add the assistant's tool call message to conversation history
                messages.append(choice.message)
                
                # Process tool calls
                if choice.message.tool_calls:
                    for tool_call in choice.message.tool_calls:
                        if tool_call.function.name == "web_search":
                            try:
                                # Parse the function arguments
                                function_args = json.loads(tool_call.function.arguments)
                                query = function_args.get("query")
                                
                                # Perform the web search
                                search_results = await self.web_search(query)
                                
                                # Add the tool response
                                messages.append({
                                    "tool_call_id": tool_call.id,
                                    "role": "tool",
                                    "name": "web_search",
                                    "content": json.dumps(search_results)
                                })
                            except json.JSONDecodeError as e:
                                logger.error(f"Error parsing tool arguments: {e}")
                                messages.append({
                                    "tool_call_id": tool_call.id,
                                    "role": "tool",
                                    "name": "web_search",
                                    "content": json.dumps([{"error": "Failed to parse search query"}])
                                })
                            except Exception as e:
                                logger.error(f"Error during web search: {e}")
                                messages.append({
                                    "tool_call_id": tool_call.id,
                                    "role": "tool",
                                    "name": "web_search",
                                    "content": json.dumps([{"error": f"Search failed: {str(e)}"}])
                                })
                
                # Get next response
                response = await self.openai_client.chat.completions.create(
                    model=self.config['openai']['model'],
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=300,
                    temperature=0.7
                )
            
            # Return final response
            content = response.choices[0].message.content
            return content.strip() if content else "I couldn't find an answer to that question."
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
# Maximum line length in bytes (IRC servers typically limit to 512 bytes total)
max_line_length = 400
# System message to guide the bot's behavior
system_message = "You are a helpful IRC bot. Keep responses concise and appropriate for IRC. Respond with a maximum of a couple of paragraphs. Do not include your own name in the response. Do not prefix your responses with your name and a colon. You have access to a web search tool that you can use to look up current information when needed."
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