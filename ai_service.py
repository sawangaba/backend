import anthropic
import os
import json

class AIService:
    def __init__(self):
        # Hardcoded key as requested by user (In production, use env vars)
        self.api_key = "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"
        self.client = anthropic.Anthropic(api_key=self.api_key)

    async def generate_agent_plan(self, user_query: str):
        system_prompt = """
        You are the 'Brain' of a Restaurant AI Agent.
        Your goal is to help the restaurant owner manage their business.
        
        You can control the UI by returning a JSON object with 'panels'.
        Available Panel Types:
        - 'bookings': Shows list of reservations.
        - 'staff': Shows list of employees on shift.
        - 'marketing': Shows ad generation tools.
        - 'text': Simple text message.
        
        Output Format (JSON ONLY):
        {
            "message": "Friendly response to the user (e.g., 'Sure, here are your bookings!')",
            "panels": [
                {
                    "id": "unique_id",
                    "type": "bookings|staff|marketing|text",
                    "data": { ... specific data for the panel ... }
                }
            ]
        }
        
        Example:
        User: "Show me today's bookings"
        Output:
        {
            "message": "Here is who is coming in today!",
            "panels": [
                { "id": "p1", "type": "bookings", "data": {} }
            ]
        }
        """
        
        try:
            message = self.client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1024,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_query}
                ]
            )
            
            text = message.content[0].text
            # Extract JSON if wrapped in markdown
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0]
            elif "```" in text:
                text = text.split("```")[1].split("```")[0]
                
            return json.loads(text.strip())
        except Exception as e:
            print(f"Error: {e}")
            return {
                "message": "I'm having trouble connecting to my brain. Here is a demo response.",
                "panels": []
            }

    async def generate_ad_content(self, prompt: str):
        try:
            message = self.client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=500,
                messages=[
                    {"role": "user", "content": f"Write a short, catchy Instagram caption for a restaurant ad about: {prompt}"}
                ]
            )
            return message.content[0].text
        except Exception as e:
            return "Come visit us for great food! #restaurant"
