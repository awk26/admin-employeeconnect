# JIA Chatbot — Admin Configuration Panel

A **separate standalone Flask project** for managing API endpoints and database
connections used by the JIA Chatbot. Zero code shared with the main chatbot.

---

## 📁 Project Structure

```
JIA_Admin_Panel/
├── app.py               ← Flask application
├── .env                 ← Environment config (login, port, DB path)
├── requirements.txt     ← Dependencies
├── admin_config.db      ← SQLite DB (auto-created on first run)
└── templates/
    ├── base.html        ← Sidebar layout
    ├── login.html       ← Login page
    ├── dashboard.html   ← Overview + stats
    ├── apis.html        ← API endpoint manager
    └── databases.html   ← Database config manager
```

---

## 🚀 Setup & Run

```bash
# 1. Create and activate virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac/Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure your credentials in .env
#    (edit ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_SECRET_KEY)

# 4. Run
python app.py
```

Open → **http://localhost:5050**
Default login → `admin` / `admin123`

---

## ✨ Features

### API Endpoint Manager
- Add/edit/delete API configurations per module
- Fields: Name, Module, Endpoint URL, HTTP Method, Auth Type + Credentials, Extra Headers, Description
- Auth types: None, Bearer Token, API Key (x-api-key header), Basic Auth
- **Live test**: Send real requests and see response, status code, latency
- Filter by Module / Auth Type / Status / Search

### Database Config Manager  
- Add/edit/delete database connections per module
- Supports: **MSSQL**, **MySQL**, **PostgreSQL**, **SQLite**
- Fields: Name, Module, DB Type, Host, Port, DB Name, Username, Password, ODBC Driver, Tables Used, Usage Notes, Description
- **Live test**: Test connection + run an optional SQL query, see up to 100 rows
- Filter by Module / DB Type / Status / Search

### Dashboard
- Summary stats (total/active APIs and DBs)
- Recent configs list
- Module distribution bar charts

### Modules
| Dropdown | Used for |
|---|---|
| 📄 PDF Document | PDF vector store / query endpoints |
| 🎫 AskIt | AskIt MCP + REST API configs |
| 👤 HRMS | HRMS2 tool API connections |
| 🎓 LMS | LMS SQL Server connection |
| 📊 MIS | MIS SQL Server connection |
| 🔍 Google Services | Gmail, Calendar, Drive API keys |

---

## 🔒 Security Notes

- Change `ADMIN_PASSWORD` and `ADMIN_SECRET_KEY` in `.env` before deploying
- Do **not** expose this admin panel on a public network without HTTPS
- The SQLite `admin_config.db` stores credentials — keep it secure
- For production, replace SQLite with a proper DB and add HTTPS

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `flask` | Web framework |
| `python-dotenv` | Load `.env` |
| `requests` | API live testing |
| `pymssql` | MSSQL connections |
| `pymysql` | MySQL connections |
| `psycopg2-binary` | PostgreSQL connections |
