# UBAAS
## Urban Behaviour Analysis and Annotation System

UBAAS is an extensible, research-oriented desktop application designed for analysing pedestrian behaviour in urban public spaces.

The platform aims to provide an integrated environment for video management, pedestrian detection, multi-object tracking, trajectory analysis, behavioural annotation, and human-in-the-loop machine learning.

The system is being developed to support urban research by enabling researchers to systematically observe, annotate, validate, and analyse pedestrian activities and interactions across different public spaces.

## Project Vision

UBAAS follows a researcher-centred approach:

**AI proposes – Researcher reviews – Researcher corrects – System learns from approved data.**

Artificial intelligence models assist researchers by generating detection, tracking, and behavioural predictions. However, researchers retain control over identity assignments, annotation corrections, validation, and approval of training data.

The long-term objective is to develop a flexible and reliable research platform that combines computer vision, behavioural analysis, and machine learning.

## Core Features

The planned platform includes:

- Video management and metadata extraction
- Pedestrian detection and multi-object tracking
- Subject identification and track management
- Trajectory visualisation and editing
- Manual and AI-assisted behavioural annotation
- Editable behavioural categories and Ethograms
- Human-in-the-loop machine learning
- Active learning and annotation review
- Model training, evaluation, and version management
- Timeline and spatial analysis
- Research-oriented data validation and export

## Technology Stack

The project is being developed using:

| Component | Technologies |
|---|---|
| Programming Language | Python 3.11+ |
| Desktop Interface | PySide6 |
| Video Processing | OpenCV, FFmpeg, FFprobe |
| Numerical Processing | NumPy |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.0 |
| Database Migrations | Alembic |
| Data Analysis | Pandas, Matplotlib |
| Data Export | CSV, Excel, JSON |
| Object Detection | YOLO (planned) |
| Object Tracking | ByteTrack, BoT-SORT (planned) |
| Deep Learning | PyTorch (planned) |
| Experiment Tracking | MLflow (planned) |

## Development Roadmap

UBAAS is being developed incrementally through the following phases:

### Phase 1 — Functional MVP
- Desktop application interface
- Database and project management
- Video import and playback
- Timestamp navigation
- Spatial segmentation
- Manual subject and track creation
- Behavioural annotation
- Timeline and data export

### Phase 2 — Detection and Tracking
- Pedestrian detection
- Multi-object tracking
- Bounding box visualisation
- Track ID management
- Trajectory visualisation and correction

### Phase 3 — Advanced Track Management
- Person Re-Identification suggestions
- Track splitting and merging
- Occlusion handling
- Subject identity review
- Trajectory editing

### Phase 4 — Behaviour Learning
- Approved annotation datasets
- Active learning
- Review queue
- Behaviour model training
- Model evaluation and versioning
- Researcher-approved predictions

### Phase 5 — Research Analysis
- Behaviour frequency analysis
- Location comparison
- Subject-level analysis
- Trajectory analysis
- Research reports and data exports
- Data quality assessment

## Current Development Status

UBAAS is currently under active development.

The initial project setup, PostgreSQL database integration, core database schema, repository and service layers, and the initial video management components have been implemented.

Current development is focused on video playback, frame extraction, and timestamp navigation.

The planned AI-based detection, tracking, and behaviour-learning modules will be introduced incrementally.

## Research and Data Integrity Principles

UBAAS is designed around the following principles:

- Original video files must remain unchanged.
- Track IDs and Subject IDs must remain distinct.
- Re-Identification systems may suggest identity matches but must not automatically confirm them.
- AI-generated annotations must not be treated as ground truth without researcher approval.
- Only validated annotations may be used as approved training data.
- Annotation changes should be traceable and recoverable.
- Video files and other large media assets should be stored separately from the relational database.

## Project Structure

The software follows a modular monolithic architecture, separating the desktop interface, video processing, database, services, annotation, tracking, and machine-learning components.

## Intended Applications

UBAAS is intended to support academic and applied research in:

- Urban pedestrian behaviour
- Public space usage
- Pedestrian movement patterns
- Social interactions in urban environments
- Behavioural observation and annotation
- Computer vision-assisted urban research

## Development Approach

The platform is developed incrementally. Each component is implemented, tested, and validated before the next development stage begins.

The long-term goal is to create a reliable, extensible, and researcher-controlled platform for urban behaviour analysis.

## License

License to be determined.