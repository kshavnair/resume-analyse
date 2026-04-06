from __future__ import annotations

import io
import json
import os
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from docx import Document
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pypdf import PdfReader


BASE_DIR = Path(__file__).parent

app = FastAPI(title="Resume Intelligence App", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


O_NET_PROFILES: dict[str, dict[str, Any]] = {
	"data_scientist": {
		"title": "Data Scientist",
		"onet_code": "15-2051.00",
		"required_skills": {
			"python",
			"statistics",
			"machine learning",
			"data visualization",
			"sql",
			"feature engineering",
			"data cleaning",
			"model evaluation",
			"critical thinking",
		},
		"technologies": {
			"pytorch",
			"tensorflow",
			"aws",
			"azure",
			"spark",
			"tableau",
			"power bi",
		},
		"market_demand_skills": {
			"python",
			"sql",
			"machine learning",
			"aws",
			"azure",
			"docker",
			"mlops",
			"pandas",
			"scikit-learn",
			"fastapi",
		},
		"salary_range": "$112,590 median annual wage (BLS 2024)",
		"growth": "34% growth (2024-2034)",
	},
	"software_developer": {
		"title": "Software Developer",
		"onet_code": "15-1252.00",
		"required_skills": {
			"programming",
			"system design",
			"testing",
			"debugging",
			"critical thinking",
			"version control",
			"api development",
			"database design",
		},
		"technologies": {
			"typescript",
			"react",
			"node.js",
			"docker",
			"kubernetes",
			"aws",
			"azure",
			"postgresql",
		},
		"market_demand_skills": {
			"typescript",
			"react",
			"sql",
			"aws",
			"docker",
			"ci/cd",
			"next.js",
			"fastapi",
			"system design",
			"testing",
		},
		"salary_range": "$133,080 median annual wage (BLS 2024)",
		"growth": "15% growth (2024-2034)",
	},
}


ATS_KEYWORDS: dict[str, set[str]] = {
	"shared": {
		"python",
		"sql",
		"git",
		"github",
		"docker",
		"ci/cd",
		"api",
		"testing",
		"agile",
		"problem solving",
	},
	"data_scientist": {
		"machine learning",
		"feature engineering",
		"model deployment",
		"mlops",
		"data pipeline",
		"scikit-learn",
		"pandas",
		"numpy",
		"tensorflow",
		"pytorch",
		"a/b testing",
	},
	"software_developer": {
		"typescript",
		"react",
		"next.js",
		"microservices",
		"system design",
		"rest api",
		"postgresql",
		"performance optimization",
		"unit testing",
		"integration testing",
	},
}


SKILL_KEYWORDS = {
	"python",
	"typescript",
	"javascript",
	"react",
	"next.js",
	"fastapi",
	"sql",
	"supabase",
	"docker",
	"kubernetes",
	"aws",
	"azure",
	"gcp",
	"pandas",
	"numpy",
	"scikit-learn",
	"tensorflow",
	"pytorch",
	"xgboost",
	"mlops",
	"ci/cd",
	"feature engineering",
	"model deployment",
	"anomaly detection",
	"data visualization",
	"power bi",
	"tableau",
	"git",
	"github",
	"rest api",
	"api",
}


SECTION_HEADERS = {
	"summary",
	"experience",
	"projects",
	"skills",
	"education",
	"certifications",
}


@dataclass
class RepoStats:
	full_name: str
	language: str | None
	stargazers_count: int
	forks_count: int
	description: str | None
	pushed_at: str | None


def extract_text_from_upload(file: UploadFile, raw_bytes: bytes) -> str:
	suffix = Path(file.filename or "").suffix.lower()

	if suffix == ".pdf":
		reader = PdfReader(io.BytesIO(raw_bytes))
		return "\n".join(page.extract_text() or "" for page in reader.pages)

	if suffix == ".docx":
		doc = Document(io.BytesIO(raw_bytes))
		return "\n".join(p.text for p in doc.paragraphs)

	try:
		return raw_bytes.decode("utf-8")
	except UnicodeDecodeError:
		return raw_bytes.decode("latin-1", errors="ignore")


def normalize_text(text: str) -> str:
	return re.sub(r"\s+", " ", text.lower()).strip()


def extract_resume_signals(text: str) -> dict[str, Any]:
	norm = normalize_text(text)
	found_skills = sorted([skill for skill in SKILL_KEYWORDS if skill in norm])
	found_sections = sorted([header for header in SECTION_HEADERS if re.search(rf"\b{re.escape(header)}\b", norm)])
	github_links = sorted(set(re.findall(r"https?://github\.com/[\w\-]+/[\w\-.]+", text, flags=re.IGNORECASE)))

	return {
		"skills": found_skills,
		"sections": found_sections,
		"github_links": github_links,
		"text_length": len(norm),
	}


def github_api_get(url: str) -> Any:
	response = requests.get(url, timeout=8)
	if response.status_code >= 400:
		return None
	return response.json()


def extract_repo_paths(links: list[str]) -> list[str]:
	repos: list[str] = []
	for link in links:
		match = re.search(r"github\.com/([\w\-]+/[\w\-.]+)", link, flags=re.IGNORECASE)
		if match:
			repos.append(match.group(1))
	return sorted(set(repos))


def fetch_github_portfolio(github_username: str | None, resume_links: list[str]) -> list[RepoStats]:
	repo_paths = extract_repo_paths(resume_links)

	if github_username:
		repos_data = github_api_get(f"https://api.github.com/users/{github_username}/repos?per_page=100")
		if isinstance(repos_data, list):
			for item in repos_data:
				full_name = item.get("full_name")
				if full_name:
					repo_paths.append(full_name)

	repo_paths = sorted(set(repo_paths))
	stats: list[RepoStats] = []

	for path in repo_paths[:30]:
		data = github_api_get(f"https://api.github.com/repos/{path}")
		if not isinstance(data, dict):
			continue
		stats.append(
			RepoStats(
				full_name=data.get("full_name", path),
				language=data.get("language"),
				stargazers_count=int(data.get("stargazers_count", 0) or 0),
				forks_count=int(data.get("forks_count", 0) or 0),
				description=data.get("description"),
				pushed_at=data.get("pushed_at"),
			)
		)

	return stats


def compute_ats_score(signals: dict[str, Any], role: str) -> tuple[int, list[str], list[str]]:
	role_keywords = ATS_KEYWORDS["shared"] | ATS_KEYWORDS.get(role, set())
	found = sorted([kw for kw in role_keywords if kw in " ".join(signals["skills"]) or kw in signals.get("raw_text", "")])
	missing = sorted(list(role_keywords - set(found)))

	keyword_score = int((len(found) / max(len(role_keywords), 1)) * 85)
	structure_bonus = min(len(signals["sections"]) * 3, 15)
	ats_score = min(100, keyword_score + structure_bonus)
	return ats_score, found, missing


def compute_market_fit(signals: dict[str, Any], role: str) -> tuple[int, list[str], list[str]]:
	profile = O_NET_PROFILES[role]
	candidate_skills = set(signals["skills"])

	target = profile["required_skills"] | profile["market_demand_skills"]
	matched = sorted(list(candidate_skills & target))
	missing = sorted(list(target - candidate_skills))
	score = int((len(matched) / max(len(target), 1)) * 100)
	return score, matched, missing


def parse_iso_datetime(value: str | None) -> datetime | None:
	if not value:
		return None
	try:
		return datetime.fromisoformat(value.replace("Z", "+00:00"))
	except ValueError:
		return None


def compute_portfolio_score(repos: list[RepoStats]) -> tuple[int, list[str], list[str]]:
	if not repos:
		return 20, [], ["No GitHub repositories were found from provided links or username."]

	now = datetime.now(timezone.utc)
	recency_points = 0
	stars_points = 0
	diversity_points = 0

	languages = {repo.language for repo in repos if repo.language}
	diversity_points = min(len(languages) * 5, 20)

	for repo in repos:
		pushed = parse_iso_datetime(repo.pushed_at)
		if pushed:
			age_days = (now - pushed).days
			if age_days <= 60:
				recency_points += 5
			elif age_days <= 180:
				recency_points += 2

		stars_points += min(repo.stargazers_count * 3, 12)
		stars_points += min(repo.forks_count * 2, 8)

	base = 30
	repo_count_bonus = min(len(repos) * 4, 20)
	score = min(100, base + repo_count_bonus + diversity_points + min(recency_points, 25) + min(stars_points, 25))

	strongest = sorted(
		repos,
		key=lambda r: (r.stargazers_count + r.forks_count, parse_iso_datetime(r.pushed_at) or datetime(1970, 1, 1, tzinfo=timezone.utc)),
		reverse=True,
	)

	strengths = [f"{repo.full_name} ({repo.language or 'Unknown'}): {repo.description or 'No description'}" for repo in strongest[:3]]
	weakest = [
		f"{repo.full_name}: add richer README metrics and deployment notes"
		for repo in strongest[-2:]
		if (repo.stargazers_count + repo.forks_count) == 0
	]
	return score, strengths, weakest


def get_openai_api_key() -> str | None:
	return os.getenv("OPENAI_API_KEY")


def maybe_extract_json(text: str) -> dict[str, Any] | None:
	text = text.strip()
	try:
		return json.loads(text)
	except json.JSONDecodeError:
		pass

	match = re.search(r"\{[\s\S]*\}", text)
	if not match:
		return None

	try:
		return json.loads(match.group(0))
	except json.JSONDecodeError:
		return None


def call_openai_json(prompt: str, temperature: float = 0.7) -> dict[str, Any] | None:
	api_key = get_openai_api_key()
	if not api_key:
		return None

	body = {
		"model": "gpt-4o-mini",
		"temperature": temperature,
		"messages": [
			{
				"role": "system",
				"content": (
					"You are an AI resume advisor. Return valid JSON only. "
					"No markdown fences, no extra commentary."
				),
			},
			{"role": "user", "content": prompt},
		],
	}

	headers = {
		"Authorization": f"Bearer {api_key}",
		"Content-Type": "application/json",
	}

	try:
		resp = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=body, timeout=30)
		if resp.status_code >= 400:
			return None
		data = resp.json()
		content = data["choices"][0]["message"]["content"]
		return maybe_extract_json(content)
	except (requests.RequestException, KeyError, IndexError, TypeError, ValueError):
		return None


def pick_temperature(variation_mode: str) -> float:
	if variation_mode == "high":
		return 0.95
	if variation_mode == "low":
		return 0.35
	return 0.7


def add_small_non_llm_variation(report: dict[str, Any]) -> dict[str, Any]:
	report = dict(report)
	improvements = list(report.get("5_recommended_resume_improvements", []))
	new_skills = list(report.get("6_recommended_new_skills", []))
	projects = list(report.get("7_suggested_portfolio_projects", []))

	random.shuffle(improvements)
	random.shuffle(new_skills)
	random.shuffle(projects)

	report["5_recommended_resume_improvements"] = improvements
	report["6_recommended_new_skills"] = new_skills
	report["7_suggested_portfolio_projects"] = projects
	return report


def maybe_llm_enhance_analysis(
	base_report: dict[str, Any],
	original_resume_text: str,
	role: str,
	variation_mode: str,
	use_llm: bool,
) -> dict[str, Any]:
	if not use_llm:
		return add_small_non_llm_variation(base_report)

	temperature = pick_temperature(variation_mode)
	profile = O_NET_PROFILES[role]

	prompt = f"""
Return JSON with exactly these keys:
- market_skill_gap_analysis_summary (array of strings)
- ats_keyword_coverage_summary (array of strings)
- portfolio_evaluation_summary (array of strings)
- recommended_resume_improvements (array of strings)
- recommended_new_skills (array of strings)
- suggested_portfolio_projects (array of strings)

Constraints:
- Base all recommendations on the provided structured data only.
- Keep advice concise and actionable.
- Do not invent candidate skills not present in data.

Target role: {profile['title']} ({profile['onet_code']})
Base report JSON:
{json.dumps(base_report, ensure_ascii=True)}

Resume text excerpt:
{original_resume_text[:4500]}
"""

	llm_json = call_openai_json(prompt=prompt, temperature=temperature)
	if not llm_json:
		return add_small_non_llm_variation(base_report)

	report = dict(base_report)
	report["2_market_skill_gap_analysis"]["llm_summary"] = llm_json.get("market_skill_gap_analysis_summary", [])
	report["3_ats_keyword_coverage"]["llm_summary"] = llm_json.get("ats_keyword_coverage_summary", [])
	report["4_portfolio_evaluation"]["llm_summary"] = llm_json.get("portfolio_evaluation_summary", [])

	if isinstance(llm_json.get("recommended_resume_improvements"), list):
		report["5_recommended_resume_improvements"] = llm_json["recommended_resume_improvements"]
	if isinstance(llm_json.get("recommended_new_skills"), list):
		report["6_recommended_new_skills"] = llm_json["recommended_new_skills"]
	if isinstance(llm_json.get("suggested_portfolio_projects"), list):
		report["7_suggested_portfolio_projects"] = llm_json["suggested_portfolio_projects"]

	report["meta"]["generation_mode"] = "llm"
	report["meta"]["variation_mode"] = variation_mode
	return report


def detect_resume_headings(text: str) -> list[str]:
	headings: list[str] = []
	for line in text.splitlines():
		clean = line.strip()
		if not clean:
			continue
		if len(clean) > 45:
			continue
		if clean.endswith(":"):
			headings.append(clean.rstrip(":"))
		elif clean.isupper() and len(clean.split()) <= 4:
			headings.append(clean.title())

	if not headings:
		headings = ["Summary", "Skills", "Projects", "Education", "Certifications"]

	seen: set[str] = set()
	ordered: list[str] = []
	for h in headings:
		h_norm = h.lower()
		if h_norm in seen:
			continue
		seen.add(h_norm)
		ordered.append(h)
	return ordered


def fallback_improved_resume(text: str, report: dict[str, Any], role: str) -> str:
	headings = detect_resume_headings(text)
	role_title = O_NET_PROFILES[role]["title"]
	recommended_skills = report.get("6_recommended_new_skills", [])[:6]
	improvements = report.get("5_recommended_resume_improvements", [])[:4]

	lines = [f"Target Role: {role_title}", ""]
	for heading in headings:
		lines.append(heading)
		if heading.lower().startswith("summary"):
			lines.append("Early-career engineer with hands-on projects in AI and software development, focused on building measurable and production-ready solutions.")
		elif heading.lower().startswith("skills"):
			lines.append("Core Skills: " + ", ".join(report["2_market_skill_gap_analysis"]["matched_skills"][:10]))
			if recommended_skills:
				lines.append("Priority Upskilling: " + ", ".join(recommended_skills))
		elif heading.lower().startswith("projects"):
			for p in report["4_portfolio_evaluation"].get("strongest_projects", [])[:3]:
				lines.append(f"- {p}")
		elif heading.lower().startswith("education"):
			lines.append("- Add your latest degree details and CGPA/percentage.")
		elif heading.lower().startswith("certification"):
			lines.append("- List recent, role-relevant certifications with completion dates.")
		else:
			lines.append("- Keep bullets impact-focused with metrics and role keywords.")
		lines.append("")

	lines.append("Improvement Checklist")
	for item in improvements:
		lines.append(f"- {item}")

	return "\n".join(lines)


def generate_improved_resume(text: str, report: dict[str, Any], role: str, variation_mode: str, use_llm: bool) -> dict[str, Any]:
	headings = detect_resume_headings(text)

	if use_llm:
		temp = pick_temperature(variation_mode)
		prompt = f"""
You are a resume optimization expert.

Task:
Rewrite the provided resume in an improved version while preserving the candidate's original section structure and overall format style.

Rules:
- Do not invent experience that is not supported by the original resume or analysis report.
- Keep section order close to detected headings.
- Integrate recommendations from the analysis report.
- Keep output as plain text resume content.

Return JSON with keys:
- improved_resume_text (string)
- changes_applied (array of strings)

Detected headings:
{json.dumps(headings, ensure_ascii=True)}

Analysis report JSON:
{json.dumps(report, ensure_ascii=True)}

Original resume text:
{text[:7000]}
"""
		llm_json = call_openai_json(prompt=prompt, temperature=temp)
		if llm_json and isinstance(llm_json.get("improved_resume_text"), str):
			return {
				"improved_resume_text": llm_json["improved_resume_text"].strip(),
				"changes_applied": llm_json.get("changes_applied", []),
				"detected_headings": headings,
				"generation_mode": "llm",
			}

	return {
		"improved_resume_text": fallback_improved_resume(text=text, report=report, role=role),
		"changes_applied": report.get("5_recommended_resume_improvements", [])[:5],
		"detected_headings": headings,
		"generation_mode": "rule-based",
	}


def build_analysis(
	text: str,
	role: str,
	github_username: str | None,
	use_llm: bool,
	variation_mode: str,
) -> dict[str, Any]:
	if role not in O_NET_PROFILES:
		raise HTTPException(status_code=400, detail="Unsupported role.")

	signals = extract_resume_signals(text)
	signals["raw_text"] = normalize_text(text)

	ats_score, ats_found, ats_missing = compute_ats_score(signals, role)
	market_score, market_matched, market_missing = compute_market_fit(signals, role)
	repos = fetch_github_portfolio(github_username, signals["github_links"])
	portfolio_score, strongest_projects, weakest_projects = compute_portfolio_score(repos)

	profile = O_NET_PROFILES[role]

	base_report = {
		"1_resume_score_summary": {
			"ATS Score": ats_score,
			"Market Fit Score": market_score,
			"Portfolio Strength Score": portfolio_score,
			"target_role": profile["title"],
			"salary_range": profile["salary_range"],
			"job_growth": profile["growth"],
		},
		"2_market_skill_gap_analysis": {
			"matched_skills": market_matched,
			"missing_high_demand_skills": market_missing[:15],
			"onet_role": f"{profile['title']} ({profile['onet_code']})",
		},
		"3_ats_keyword_coverage": {
			"keywords_found": ats_found,
			"keywords_missing": ats_missing[:20],
			"resume_sections_detected": signals["sections"],
		},
		"4_portfolio_evaluation": {
			"github_repositories_analyzed": len(repos),
			"strongest_projects": strongest_projects,
			"weakest_projects": weakest_projects,
		},
		"5_recommended_resume_improvements": [
			"Add measurable project outcomes (accuracy, latency, scale, or business impact) in each bullet.",
			"Use ATS-friendly section headings: Summary, Skills, Experience, Projects, Education, Certifications.",
			"Mirror role keywords from job descriptions into project descriptions where genuinely applicable.",
			"Prioritize top 8-12 role-relevant skills near the top of the resume.",
		],
		"6_recommended_new_skills": market_missing[:8],
		"7_suggested_portfolio_projects": [
			"Build an end-to-end model deployment project with monitoring and retraining workflow.",
			"Create a production-ready API project with tests, CI/CD, and cloud deployment.",
			"Develop a data pipeline project that includes ingestion, transformation, and analytics dashboard.",
		],
		"meta": {
			"generated_at_utc": datetime.now(timezone.utc).isoformat(),
			"generation_mode": "rule-based",
			"variation_mode": variation_mode,
			"data_sources": [
				"O*NET Skills Database (role-aligned skill baselines)",
				"Job Market Data (demand trends and technologies)",
				"GitHub Portfolio Data (repo quality and activity)",
				"ATS Keyword Libraries (role keyword coverage)",
			],
		},
	}

	return maybe_llm_enhance_analysis(
		base_report=base_report,
		original_resume_text=text,
		role=role,
		variation_mode=variation_mode,
		use_llm=use_llm,
	)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
	return templates.TemplateResponse(request=request, name="index.html", context={})


@app.get("/llm-status")
async def llm_status() -> JSONResponse:
	api_key = get_openai_api_key()
	return JSONResponse(
		{
			"llm_configured": bool(api_key),
			"provider": "openai",
		}
	)


@app.post("/analyze")
async def analyze_resume(
	resume: UploadFile = File(...),
	target_role: str = Form("data_scientist"),
	github_username: str | None = Form(default=None),
	use_llm: bool = Form(default=False),
	variation_mode: str = Form(default="medium"),
) -> JSONResponse:
	if not resume.filename:
		raise HTTPException(status_code=400, detail="Please upload a resume file.")

	raw_bytes = await resume.read()
	if not raw_bytes:
		raise HTTPException(status_code=400, detail="Uploaded file is empty.")

	text = extract_text_from_upload(resume, raw_bytes)
	if len(normalize_text(text)) < 80:
		raise HTTPException(status_code=400, detail="Resume text is too short to analyze.")

	report = build_analysis(
		text=text,
		role=target_role,
		github_username=github_username,
		use_llm=use_llm,
		variation_mode=variation_mode,
	)
	return JSONResponse(report)


@app.post("/rewrite-resume")
async def rewrite_resume(
	resume: UploadFile = File(...),
	target_role: str = Form("data_scientist"),
	github_username: str | None = Form(default=None),
	use_llm: bool = Form(default=True),
	variation_mode: str = Form(default="medium"),
) -> JSONResponse:
	if not resume.filename:
		raise HTTPException(status_code=400, detail="Please upload a resume file.")

	raw_bytes = await resume.read()
	if not raw_bytes:
		raise HTTPException(status_code=400, detail="Uploaded file is empty.")

	text = extract_text_from_upload(resume, raw_bytes)
	if len(normalize_text(text)) < 80:
		raise HTTPException(status_code=400, detail="Resume text is too short to rewrite.")

	report = build_analysis(
		text=text,
		role=target_role,
		github_username=github_username,
		use_llm=use_llm,
		variation_mode=variation_mode,
	)

	rewrite_output = generate_improved_resume(
		text=text,
		report=report,
		role=target_role,
		variation_mode=variation_mode,
		use_llm=use_llm,
	)

	return JSONResponse(
		{
			"analysis": report,
			"resume_rewrite": rewrite_output,
		}
	)

