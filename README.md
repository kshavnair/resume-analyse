# Resume Intelligence Web App

Web app that analyzes uploaded resumes and returns a 7-part report:

1. Resume Score Summary
2. Market Skill Gap Analysis
3. ATS Keyword Coverage
4. Portfolio Evaluation
5. Recommended Resume Improvements
6. Recommended New Skills
7. Suggested Portfolio Projects

## Features

- Upload resume in PDF, DOCX, or TXT.
- Role-targeted analysis for Data Scientist or Software Developer.
- ATS scoring based on keyword and section coverage.
- Market-fit scoring using O*NET-aligned role skill baselines and job-demand skill sets.
- Portfolio strength analysis from GitHub links in resume and optional GitHub username.
- Optional AI generation mode for more varied, ChatGPT-style responses.
- One-click "Generate Improved Resume" that rewrites your resume in the same structure using suggestions.

## Setup

```bash
pip install -r requirements.txt
```

## Run

```bash
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000` in your browser.

## Notes

- This app only recommends skills it can map to configured role and demand data.
- Portfolio evaluation uses public GitHub API data.
- For best results, include clear section headings and project links in your resume.
- To enable AI mode, set environment variable `OPENAI_API_KEY` before starting server.

## API Endpoints

- `POST /analyze`: Analyze uploaded resume and return the 7-section report.
- `POST /rewrite-resume`: Returns analysis + improved resume draft in same detected format.
