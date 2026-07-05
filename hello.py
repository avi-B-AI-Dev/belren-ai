from dotenv import load_dotenv
from litellm import completion

# Load environment variables from .env file
load_dotenv()

# Send a message to Claude via LiteLLM
response = completion(
    model="anthropic/claude-sonnet-4-5",
    messages=[
        {"role": "user", "content": "Say hello and tell me you're working."}
    ]
)

# Print the response
print(response.choices[0].message.content)