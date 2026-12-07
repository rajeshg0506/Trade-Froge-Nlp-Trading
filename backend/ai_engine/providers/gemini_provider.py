from google import genai
from django.conf import settings


class GeminiProvider:

    def __init__(self):

        self.client = genai.Client(
            api_key=settings.GOOGLE_API_KEY
        )

        self.model = settings.GOOGLE_MODEL

        print("=" * 60)
        print("GOOGLE MODEL:", self.model)
        print("GOOGLE KEY FOUND:", bool(settings.GOOGLE_API_KEY))
        print("=" * 60)

    def generate(
        self,
        system_prompt,
        user_prompt
    ):

        response = self.client.models.generate_content(

            model=self.model,

            contents=[
                {
                    "role": "user",
                    "parts": [
                        {
                            "text":
                                system_prompt
                                + "\n\n"
                                + user_prompt
                        }
                    ]
                }
            ]

        )

        if not response.text:

            raise Exception(
                "Gemini returned an empty response."
            )

        return response.text.strip()
