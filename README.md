# Blog API

![tests](https://github.com/rp-parthi/blog-api/actions/workflows/tests.yml/badge.svg)

A blog API with Tamil and English posts, drafts, tags, search and safe Markdown rendering. Built with Django and Django REST Framework.

## Features

- Author-only editing: only a post's author can change or delete it
- Drafts: new posts are hidden until published
- Slugs that never change, so shared links keep working
- Tags, search, language filter and pagination
- Markdown bodies, rendered to sanitized HTML

## Tech stack

Python, Django, Django REST Framework, python-markdown with Pygments, nh3 (HTML sanitizing), python-dotenv, SQLite

## Quick start

```bash
git clone https://github.com/rp-parthi/blog-api.git
cd blog-api
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/admin/` to create tags and write posts.

## Running the tests

```bash
python manage.py test
```

## API

| Method | Endpoint | Who | What |
|---|---|---|---|
| GET | `/api/posts/` | Everyone | List published posts (authors also see their own drafts) |
| POST | `/api/posts/` | Logged in | Create a post (starts as a draft) |
| GET | `/api/posts/<slug>/` | Everyone | One post |
| PATCH, PUT, DELETE | `/api/posts/<slug>/` | The post's author | Edit or delete |

Query parameters for the list: `language` (`en` or `ta`), `tag` (a tag slug), `search`, `page`.

```bash
# read
curl "http://127.0.0.1:8000/api/posts/?language=ta&tag=django"

# create (curl asks for the password)
curl -X POST http://127.0.0.1:8000/api/posts/ \
  -H "Content-Type: application/json" \
  -d '{"title": "Hello", "body": "**First** post", "tags": ["django"]}' \
  -u yourusername
```

## Design decisions

- Slugs are immutable, to protect links.
- Markdown is stored as written and sanitized on output.
- Drafts are hidden in a single queryset helper used by the list and detail views.
- Tamil posts take an English slug, because Django's `slugify` drops Tamil vowel signs.

## Roadmap

- Server-rendered pages
- Deployment
