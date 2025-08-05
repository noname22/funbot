# FunBot - IRC Bot with OpenAI Integration

An IRC bot written in Python using pydle that connects to LinkNet (or other IRC networks) and responds to messages using OpenAI API.

## Features

- Connects to IRC servers with SSL support
- Configurable via TOML file
- Responds to messages when addressed by name
- Uses OpenAI API (configurable for other providers like OpenRouter)
- Easy to extend and customize

## Requirements

- Python 3.7+
- pip

Note: The bot uses the DuckDuckGo search API, which requires the `ddgs` package (formerly known as `duckduckgo-search`).

## Installation

1. Clone this repository:
   ```
   git clone <repository-url>
   cd funbot
   ```

2. Install the required packages:
   ```
   pip install -r requirements.txt
   ```

This will install all necessary dependencies including `ddgs` for web search functionality.

## Configuration

The bot will automatically create a configuration file at `~/.config/funbot/config.toml` on first run. You can also manually create this file with the following content:

```toml
# IRC Configuration
[irc]
server = "irc.link-net.org"
port = 6697
ssl = true
nickname = "FunBot"
realname = "FunBot"
username = "funbot"
channels = ["#test"]
# Alternative names the bot will respond to (useful when primary nickname is taken)
alternative_names = ["FunBot1", "FunBot2"]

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
```

For OpenRouter or other providers, change the `base_url` accordingly:
- OpenRouter: `https://openrouter.ai/api/v1`

### Configuration Options

- `context_lines`: Number of previous messages to send as context to the OpenAI API (default: 10)
- `rate_limit`: Minimum number of seconds between lines sent to IRC (default: 1.0) - Located in the `[bot]` section
- `max_line_length`: Maximum line length in bytes (default: 400) - Located in the `[bot]` section
- `system_message`: System message to guide the bot's behavior (default: "You are a helpful IRC bot. Keep responses concise and appropriate for IRC. Respond with a maximum of a couple of paragraphs. Do not include your own name in the response. Do not prefix your responses with your name and a colon. You have access to a web search tool that you can use to look up current information when needed.") - Located in the `[bot]` section
- `alternative_names`: List of alternative names the bot will respond to (default: []) - Located in the `[irc]` section

### Customizing the System Message

You can customize the system message to change the bot's behavior. For example:
- Make the bot more formal or casual
- Instruct it to respond in a specific language
- Set different length limits
- Give it a specific personality or role

The system message is sent to the OpenAI API as the first message with role "system", which strongly influences the AI's behavior.

### Using Alternative Names

If your primary nickname is taken on a server, you can specify alternative names that the bot will also respond to. This is particularly useful when running the bot on multiple servers where the primary nickname might be unavailable.

Set the `alternative_names` parameter in the `[irc]` section as a list of strings:

```toml
alternative_names = ["FunBot1", "FunBot2", "FunBot_"]
```

The bot will respond to messages addressed to any of these names using the same colon, comma, or space separators as the primary name.

### Line Length Limiting

IRC servers typically have a maximum message length of 512 bytes, which includes protocol overhead. To ensure reliable delivery, the bot limits lines to `max_line_length` bytes (default: 400).

Long lines are automatically split into multiple messages while preserving Unicode characters correctly. The splitting algorithm properly handles multi-byte Unicode characters to avoid breaking them across messages.

You can adjust this limit in the configuration:

```toml
max_line_length = 400
```

Setting this value too close to 512 may cause issues with IRC protocol overhead, so it's recommended to keep it at 400 or below.

### Web Search Capability

The bot has built-in web search functionality using the DuckDuckGo API. When the AI determines that a question requires current information, it can automatically perform a web search and use the results to formulate a response.

The bot will automatically:
- Search for relevant information when asked factual questions
- Provide citations for information found
- Handle search errors gracefully

No additional configuration is required to enable this feature. The AI will automatically decide when to use the web search tool based on the conversation context.

## Usage

### Method 1: Using the startup script (recommended)

```
./start.sh
```

The startup script will automatically create a virtual environment and install dependencies if needed.

### Method 2: Direct execution

```
python bot.py
```

### Method 3: As a systemd service (Linux)

1. Modify `funbot.service` to match your system configuration
2. Copy to systemd directory:
   ```
   sudo cp funbot.service /etc/systemd/system/
   ```
3. Enable and start the service:
   ```
   sudo systemctl enable funbot
   sudo systemctl start funbot
   ```

In IRC channels, address the bot by its nickname followed by a colon, comma, or space:

```
FunBot: Hello, how are you?
FunBot, What's the weather like today?
FunBot how are you doing?
```

The bot will maintain conversation context with other users, sending the last `context_lines` messages (default: 10) to the OpenAI API for better contextual responses.

The bot implements per-line rate limiting, ensuring that each line sent to IRC is delayed by at least `rate_limit` seconds (default: 1.0) from the previous line. This prevents the bot from flooding the IRC channel with multi-line responses.

The bot automatically removes its own name prefix from responses if present, preventing redundant name prefixes in the output.

The bot also implements line length limiting, ensuring that no single line exceeds `max_line_length` bytes (default: 400) when sent to IRC. Lines that are too long are automatically split into multiple messages while preserving Unicode characters correctly.

## License

MIT