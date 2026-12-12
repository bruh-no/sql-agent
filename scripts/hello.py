from dotenv import load_dotenv
import anthropic

load_dotenv()                       # reads .env and makes ANTHROPIC_API_KEY available
client = anthropic.Anthropic()      # finds the key automatically

response = client.messages.create(
    model="claude-haiku-5-5",
    max_tokens=200,
    messages=[{"role": "user", "content": "In one sentence, what is a SQL JOIN?"}],
)
print(response.content[0].text)