import requests

from django.conf import settings


class OpenRouterProvider:

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self):

        self.api_key = settings.OPENROUTER_API_KEY

        self.model = settings.OPENROUTER_MODEL

        print("=" * 60)
        print("OPENROUTER MODEL:", self.model)
        print("OPENROUTER KEY FOUND:", bool(settings.OPENROUTER_API_KEY))
        print("=" * 60)

    def generate(
        self,
        system_prompt,
        user_prompt
    ):

        payload = {

            "model": self.model,

            "messages": [

                {
                    "role": "system",
                    "content": system_prompt
                },

                {
                    "role": "user",
                    "content": user_prompt
                }

            ],

            "temperature": 0.2

        }

        response = requests.post(

            self.URL,

            headers={

                "Authorization": f"Bearer {self.api_key}",

                "Content-Type": "application/json"

            },

            json=payload,

            timeout=180

        )

        if response.status_code != 200:
            print("OpenRouter Status:", response.status_code)
            print("OpenRouter Response:", response.text)
            response.raise_for_status()

        data = response.json()

        return data["choices"][0]["message"]["content"].strip()