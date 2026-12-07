# Project instructions

- Keep this an educational, local-only portfolio project. Do not introduce services, frameworks, or phases beyond the roadmap without the user's direction.
- Keep the business database accessible only through named functions in `app/tools.py`. Never let a model or API request issue SQL directly.
- The simulated customer is fixed as `CUSTOMER_ID` in `app/database.py`; every order tool must enforce ownership.
- Support ticket creation must require an explicit `confirmed=True` request after the API has presented the ticket details for confirmation.
- Use fictional data only. Do not commit generated databases, model files, secrets, or virtual environments.
- Explain material Python and AI engineering choices in the README or concise code comments.
- Run `python -m pytest` after behavior changes and report the exact outcome.
