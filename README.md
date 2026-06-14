# Home Security Control Center

## Stack
- Frontend: HTML, CSS, JavaScript
- Backend: Python Flask
- Database: SQLite
- Detection: OpenCV motion detection inside a saved ROI

## Project Layout
```text
HomeSecurity/
|-- app.py
|-- homesecurity/
|   |-- config.py
|   |-- db.py
|   |-- schema.sql
|   |-- repositories/
|   |-- routes/
|   |-- services/
|   `-- utils/
|-- static/
|   |-- css/app.css
|   `-- js/app.js
|-- templates/
|   |-- base.html
|   `-- index.html
|-- data/
|   |-- alerts/
|   |-- sqlite/
|   `-- uploads/
`-- requirements.txt
```

## Setup & Installation

1. **Clone the repository**:
   ```bash
   git clone <repository-url>
   cd HomeSecurity
   ```

2. **Create a virtual environment & install requirements**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure Environment Variables**:
   Copy `.env.example` to `.env` and fill in your configuration:
   ```powershell
   copy .env.example .env
   ```
   Open `.env` and enter your specific settings (e.g. Telegram token, chat ID, etc.). **Do not commit `.env` to Git.**

## Run the Application

```powershell
.\.venv\Scripts\python.exe app.py
```
Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Run From Anywhere
After setting up the virtual environment, you can register a local command to run from any terminal:
```powershell
homesecurity
```
*(This command runs the app using the python interpreter in your `.venv` and is installed on your user PATH).*

## Workflow
1. Upload a video in the web interface.
2. Click **Draw ROI** and place at least 3 points on the video preview.
3. Click **Save ROI**.
4. Click **Start Detection**.
5. Review real-time intruder notifications sent to Telegram / WhatsApp, and browse alert snapshots saved under `data/alerts/`.

## Technical Notes
- Uploaded videos are stored locally under `data/uploads/`.
- Alert logs and ROI points are saved in a local SQLite database under `data/sqlite/homesecurity.db`.
- Both directories are excluded from Git to keep the repository clean and lightweight.
- The web-based Flask application uses a fast, lightweight OpenCV motion-detection pipeline.
- Custom YOLOv9 code and standalone scripts are located in the `yolov9/` folder and `detect.py` for advanced CLI detection.
