 <div align="center">

  <img src="assets/logo.png" alt="ATHLETIX AI Logo" width="180"/>

  # ATHLETIX AI

  **TRAIN SMARTER. MOVE BETTER. PERFORM STRONGER.**

  A unified sports performance, biomechanics, and athlete development platform.

  <br/>

  ![React](https://img.shields.io/badge/React-61DAFB?style=for-the-badge&logo=react&logoColor=black)
  ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
  ![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
  ![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

  [Explore Repository](https://github.com/Tejes-alt/Athletix-AI) · [Documentation](docs/) · [Report an Issue](https://github.com/Tejes-alt/Athletix-AI/issues)

</div>

---

## ⚡ Beyond the Scoreboard

Performance is more than numbers. It's technique, consistency, recovery, and continuous improvement.

**ATHLETIX AI** brings these elements together in one connected workspace, helping athletes understand their performance and coaches make informed training decisions.

## ✦ The Platform

<table>
<tr>
<td width="50%" valign="top">

### 🎥 Video Analysis
Review sports footage, extract movement data, and examine technique.

</td>
<td width="50%" valign="top">

### 🦴 Biomechanics
Measure joint angles, range of motion, movement patterns, and repetition consistency.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🏋️ Training Arena
Build training plans, organize exercises, and track workout sessions.

</td>
<td width="50%" valign="top">

### 📈 Athlete Evolution
Track performance history, personal baselines, goals, and progress.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🧬 Digital Twin
Maintain an evolving performance profile for each athlete.

</td>
<td width="50%" valign="top">

### 🔬 Research Lab
Run statistical analyses, manage experiments, and generate research reports.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 📚 Knowledge Base
Organize reference materials and retrieve relevant technical information.

</td>
<td width="50%" valign="top">

### 🤝 Coach Workspace
Manage athlete profiles, review assessments, and provide technique feedback.

</td>
</tr>
</table>

## 🏆 Built for Multiple Sports

| Sport | Platform Focus |
|---|---|
| 🏋️ Strength Training | Exercise and movement analysis |
| ⚽ Football | Sport-specific movement profiles |
| 🏀 Basketball | Sport-specific movement profiles |
| 🏏 Cricket | Sport-specific movement profiles |
| 🏃 Athletics | Sport-specific movement profiles |

## ⚙️ Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | MongoDB |
| Vector Database | ChromaDB |
| Computer Vision | OpenCV, MediaPipe |
| Data Processing | NumPy, SciPy, pandas |
| Infrastructure | Docker, Docker Compose |
| Testing | Pytest, Playwright |
| CI/CD | GitHub Actions |

## 🏗️ Architecture

```text
                    ATHLETIX AI
                         │
                React + TypeScript
                         │
                      FastAPI
                         │
          ┌──────────────┼──────────────┐
          │              │              │
       MongoDB        ChromaDB      Video Worker
          │              │              │
          └──────────────┼──────────────┘
                         │
              Analysis & Processing
                         │
                Performance Insights
```

## 🚀 Getting Started

### Prerequisites

- Git
- Docker Desktop or Docker Engine
- Docker Compose

### Installation

**1. Clone the repository**

```bash
git clone https://github.com/Tejes-alt/Athletix-AI.git
cd Athletix-AI
```

**2. Configure environment variables**

```bash
cp backend/.env.example backend/.env
```

Configure the required database, authentication, and service settings in `backend/.env`. Add your own credentials locally. Never commit secrets.

**3. Start the application**

```bash
docker compose up --build -d
```

### Access the Platform

| Service | Address |
|---|---|
| Web Application | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| API Documentation | http://localhost:8000/docs |

## 🧪 Testing

**Backend**

```bash
cd backend
python -m pytest -q
```

**Frontend**

```bash
cd frontend
npm ci
npm test
npm run build
```

## 📂 Project Structure

```text
ATHLETIX-AI/
├── assets/             # Project branding and images
├── backend/            # API, services and processing
├── frontend/           # Web application
├── docs/               # Technical documentation
├── infra/              # Infrastructure configuration
├── scripts/            # Utility and maintenance scripts
├── docker-compose.yml
├── docker-compose.prod.yml
└── README.md
```

## 🛣️ Development

ATHLETIX AI is an actively developed project. Features, integrations, and deployment configurations continue to evolve through testing and refinement.

Contributions, suggestions, and issue reports are welcome.

---

<div align="center">

  <img src="assets/logo.png" alt="ATHLETIX AI" width="90"/>

  ### BUILT FOR THE NEXT REP. THE NEXT RECORD. THE NEXT LEVEL.

  **ATHLETIX AI**

  Sports Performance · Biomechanics · Athlete Development

  [GitHub Repository](https://github.com/Tejes-alt/Athletix-AI)

</div>
