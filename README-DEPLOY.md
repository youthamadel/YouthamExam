# YouthamExam - demo deployment package

This package is prepared for a public TEST deployment.

## Demo login
- Student ID: 1001
- Password: demo1234

The included students.xlsx contains ONLY this dummy demo account. Do not add real student information to a public Git repository.

## Deploy
1. Create a GitHub repository and upload the contents of this folder.
2. In Render, choose New + -> Web Service and connect that repository.
3. Use:
   - Runtime: Python
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT app:app`
4. Add an environment variable named `SECRET_KEY` with a long random value (Render can generate one).
5. Deploy. Render will provide a public `onrender.com` URL.

## Important limitations of this first demo
- This version still uses an Excel workbook as storage.
- Render's free service has an ephemeral filesystem. Changes to the workbook (attempts, answers, submissions, Allowed flags) can be lost when the service restarts or redeploys.
- It is a demo only. Do not use real student data or a live/high-stakes exam until persistent database storage and admin controls are implemented.
- Keep one worker only; Excel file writes are not suitable for multiple server workers.
