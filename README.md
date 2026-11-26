# Health Diagnosis Assistant Agent

This project keeps the supplied website's HTML, CSS, page layout, labels and user-facing features. The implementation is changed to a Python Flask backend with an SQLite database.

## Features retained
- Sign in / create account
- Dashboard and navigation
- AI health chatbot with image attachment UI
- Emergency medicine order form
- Ambulance request form and emergency call links (108 / 112)
- Stroke-risk form and in-browser CSV model training
- Existing page styling and responsive layout

## Backend and database
- `app.py`: Flask REST API, authentication, validation and business logic
- `health_assistant.db`: created automatically on first run
- SQLite tables: `users`, `orders`, `ambulance_requests`, `chat_counts`, `models`, `chat_messages`
- Passwords are stored as Werkzeug password hashes, not plain text.
- User records, orders, ambulance requests, chat counts and trained model parameters are stored in SQLite.

## Run on Windows
1. Install Python 3.10 or newer.
2. Open Command Prompt in this project folder.
3. Create and activate a virtual environment:

   ```bat
   py -m venv venv
   venv\Scripts\activate
   ```

4. Install packages:

   ```bat
   pip install -r requirements.txt
   ```

5. Start the application:

   ```bat
   python app.py
   ```

6. Open `http://127.0.0.1:5000` in Chrome.

## Optional AI chatbot
The app works without an API key using basic offline safety guidance. For AI-generated responses, set an OpenAI API key before starting the server:

```bat
set OPENAI_API_KEY=your_api_key_here
set OPENAI_MODEL=gpt-4.1-mini
python app.py
```

Do not share or commit your API key. The optional AI service is not a medical diagnosis system.

## Important demo notes
- The ambulance and medicine modules save requests to the local database; they do not contact a real pharmacy, dispatch centre or ambulance provider.
- The order/ambulance progress labels are demo statuses, not live logistics tracking.
- The stroke risk model is a screening prototype and must not be used for diagnosis or treatment decisions.
- Before public deployment, set a strong `SECRET_KEY`, use HTTPS, add rate limiting/CSRF protections, and arrange appropriate privacy and clinical review.
