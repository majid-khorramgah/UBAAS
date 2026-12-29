# UBAAS
## Urban Behaviour Analysis and Annotation System

**An Extensible, Research-Oriented Platform for Urban Pedestrian Behaviour Analysis, Video Annotation, Trajectory Tracking, and Human-in-the-Loop Machine Learning**

---

## Desktop release preview v0.3.1

Native packaging for the Phase 18.21.6 Hotfix 2 workspace is available through
the [Desktop release workflow](.github/workflows/desktop-release.yml).
Targets: Windows x64 (setup/ZIP), Ubuntu 24.04 x64 (DEB/tar.gz), macOS
Apple Silicon (DMG). See [Desktop installation and build guide](docs/DESKTOP_RELEASE.md).
PostgreSQL and local data storage are configured graphically at startup.
CPU-only OSNet comparison uses externally supplied trusted exports. All
existing research and source-development workflows remain available.
No real research data or model weights are bundled. This is an unsigned
development preview, not a fully validated scientific or production release.

## 1. Overview

UBAAS (Urban Behaviour Analysis and Annotation System) is an extensible, research-oriented desktop application designed to support the systematic analysis of pedestrian behaviour in urban public spaces.

The platform provides an integrated environment for managing video recordings, detecting pedestrians, tracking their movements, identifying research subjects, analysing trajectories, annotating behavioural events, and conducting research-oriented spatial and temporal analyses.

UBAAS aims to bridge the gap between traditional manual behavioural observation and modern AI-assisted video analysis by combining computer vision, structured annotation, database management, and human-in-the-loop machine learning within a unified research platform.

The software is intended for researchers, urban planners, architects, transport researchers, behavioural scientists, and computer vision specialists who need reliable tools to investigate how people use, interact with, and move through public urban environments.

Unlike conventional object detection or video analytics applications, UBAAS is designed around the requirements of academic research. It distinguishes between automated predictions and validated research observations, preserves annotation histories, supports manual corrections, and maintains explicit relationships between videos, spatial locations, subjects, trajectories, and behavioural events.

The ultimate objective is to create a flexible and scientifically reliable environment in which researchers can transform raw urban video recordings into structured, traceable, and analysable behavioural datasets.

---

## 2. Project Vision and Core Philosophy

UBAAS follows a researcher-centred and human-supervised AI development philosophy:

> **AI proposes – Researcher reviews – Researcher corrects – System learns from approved data.**

Artificial intelligence is intended to assist researchers rather than replace their judgement.

The system can generate candidate pedestrian detections, tracking associations, identity-matching suggestions, and behavioural predictions. However, the researcher remains responsible for reviewing uncertain results, correcting errors, confirming identity relationships, and approving annotations.

This philosophy establishes four fundamental principles:

1. **AI-Assisted Analysis:** Machine learning models reduce repetitive manual work and provide candidate observations.
2. **Human Supervision:** Researchers retain control over the interpretation and validation of AI-generated results.
3. **Research Data Integrity:** Approved observations, predictions, and corrections remain distinguishable and traceable.
4. **Continuous Improvement:** Validated annotations can be used to improve future models through controlled training and evaluation workflows.

UBAAS is not intended to be a black-box analytics system. It is designed to make the analytical process transparent, editable, reproducible, and suitable for academic investigation.

---

## 3. Research Objectives

UBAAS is being developed to support several interconnected research objectives.

### 3.1 Pedestrian Behaviour Analysis

- Identify and classify pedestrian activities in public spaces.
- Analyse behavioural patterns across different urban environments.
- Examine pedestrian interactions and group activities.
- Investigate the temporal distribution of behaviours.
- Compare behavioural characteristics across locations.

### 3.2 Pedestrian Movement and Trajectory Analysis

- Reconstruct pedestrian movement paths from video recordings.
- Analyse movement direction, duration, and spatial distribution.
- Identify entry and exit patterns.
- Examine stopping, waiting, walking, and other movement-related activities.
- Compare movement patterns across different observation periods.

### 3.3 Public Space Usage Analysis

- Investigate how pedestrians occupy and use urban public spaces.
- Examine the relationship between spatial configuration and pedestrian behaviour.
- Identify frequently used areas and activity locations.
- Analyse the distribution of stationary and movement-based activities.
- Compare behavioural patterns across different urban locations.

### 3.4 AI-Assisted Behavioural Research

- Reduce repetitive manual annotation.
- Generate candidate behavioural observations.
- Prioritise uncertain predictions for researcher review.
- Build validated behavioural datasets.
- Evaluate and improve machine learning models using approved research annotations.

---

## 4. Core System Capabilities

UBAAS is designed as a collection of interconnected modules.

The following capabilities describe the intended platform. Their implementation status varies according to the development roadmap.

### 4.1 Project Management

Provides the organisational foundation for research activities.

Responsibilities:

- Create and manage research projects.
- Maintain project metadata and descriptions.
- Associate videos with research projects.
- Organise observations and spatial segments.
- Maintain project-level configuration.
- Support multiple independent research projects.

### 4.2 Video Management

Manages original video recordings and their associated metadata.

Supported input formats are intended to include:

- MP4
- MOV
- AVI
- MKV

Video management responsibilities:

- Import video files.
- Extract technical metadata.
- Maintain video references and file paths.
- Retrieve video duration, resolution, frame rate, and codec information.
- Associate recordings with projects and spatial segments.
- Support video playback and timestamp navigation.
- Preserve the original recording and its timestamps.

Video metadata includes:

| Attribute | Description |
|---|---|
| Video ID | Unique database identifier |
| Project ID | Associated research project |
| File Name | Original video filename |
| File Path | Video storage location |
| Duration | Total recording duration |
| Resolution | Frame width and height |
| Frame Rate | Frames per second |
| Codec | Video encoding information |
| File Size | Original file size |
| Imported Date | Date of registration |

Original video recordings must not be modified during analysis.

### 4.3 Spatial Segmentation

Spatial segmentation provides a mechanism for associating temporal portions of a video with specific physical locations.

A single video may contain multiple observation locations or spatial segments.

A spatial segment can contain:

- Segment ID
- Location Name
- City
- Country
- Start Timestamp
- End Timestamp
- Description
- Research Notes

For example, a research project may contain observation segments such as:

- Piccadilly Gardens
- Market Street
- Bridgewater Canal
- Sennaya Square
- Sadovaya Street
- Summer Garden

These segments are logical time-and-location references, not separate physical video files.

The original recording remains intact, and its original timestamps are preserved.

During annotation, UBAAS can identify the corresponding spatial segment from the event timestamp.

### 4.4 Pedestrian Detection

The pedestrian detection module identifies people appearing in individual video frames.

Its responsibilities include:

- Process video frames.
- Detect pedestrian bounding boxes.
- Estimate detection confidence.
- Identify object classes.
- Generate structured detection results.
- Support configurable detection thresholds.
- Provide detection outputs to the tracking subsystem.

The initial detection architecture is designed around a model-independent interface, allowing different detection backends to be integrated without changing the rest of the application.

YOLO is planned as an initial detection backend.

Detection results represent observations in individual frames. They do not automatically represent persistent individuals or research identities.

### 4.5 Multi-Object Tracking

The tracking module associates detections across consecutive video frames to reconstruct individual movement paths.

Its responsibilities include:

- Associate detections between frames.
- Generate and maintain Track IDs.
- Estimate object movement.
- Maintain tracking confidence.
- Handle temporarily missing detections.
- Identify possible track interruptions.
- Support alternative tracking algorithms.
- Provide trajectory information to downstream modules.

Planned tracking algorithms include:

- ByteTrack
- BoT-SORT

The system is intended to support comparisons between tracking approaches.

Tracking outputs must remain editable and subject to researcher review.

### 4.6 Subject Identification and Management

Subject management introduces a research-level identity that is independent of the tracking process.

UBAAS explicitly distinguishes between three concepts:

**Detection ID**

Represents an individual object observation in a specific video frame.

**Track ID**

Represents a continuous or temporally defined movement trajectory generated by a tracking algorithm or created manually.

**Subject ID**

Represents a research-level pedestrian identity.

These identifiers must not be treated as interchangeable.

For example, a pedestrian may appear in a video, leave the visible area, and subsequently reappear.

The tracking system may create two separate tracks:

- Track 014
- Track 027

A Re-Identification model may suggest that both tracks belong to Subject 006.

However, UBAAS must not automatically merge these tracks or confirm their shared identity.

The researcher must review and approve the proposed relationship.

### 4.7 Person Re-Identification

The Re-Identification subsystem is intended to suggest possible identity matches between different tracks.

Potential responsibilities:

- Extract pedestrian appearance representations.
- Compare track-level visual features.
- Calculate similarity scores.
- Generate candidate identity matches.
- Prioritise uncertain matches for review.
- Record researcher decisions.

Planned approaches may include OSNet and compatible person Re-Identification architectures.

Re-Identification is an assistance mechanism, not an automatic identity-confirmation system.

Possible researcher decisions:

- Confirm Match
- Reject Match
- Request Further Review

All identity decisions should remain traceable.

### 4.8 Trajectory Analysis and Editing

The trajectory module provides tools for visualising, inspecting, and correcting pedestrian movement paths.

Planned capabilities:

- Display bounding boxes.
- Visualise trajectory lines.
- Display pedestrian IDs.
- Show movement direction.
- Identify entry and exit points.
- Display last visible timestamps.
- Correct inaccurate trajectories.
- Split incorrect tracks.
- Merge approved track segments.
- Handle occlusions and tracking interruptions.
- Record trajectory revisions.

Manual corrections must be distinguishable from automatically generated tracking results.

### 4.9 Behavioural Annotation

Behavioural annotation is one of the central components of UBAAS.

The module allows researchers to describe pedestrian activities through structured behavioural events.

It supports:

- Manual annotation.
- AI-assisted annotation.
- Instantaneous events.
- Duration-based events.
- Subject-level annotation.
- Optional track-level references.
- Spatial segment association.
- Confidence scores.
- Annotation notes.
- Validation and approval status.

#### Initial Ethogram

UBAAS starts with an editable set of behavioural categories.

| Code | Behaviour |
|---|---|
| WALK | Walking |
| RUN | Running |
| STAND | Standing |
| SIT | Sitting |
| WAIT | Waiting |
| PHONE | Using a mobile phone |
| SMOKING | Smoking |
| CYCLING | Cycling |
| SOCIAL | Social interaction |
| GROUP | Group activity |
| BENCH_USE | Using a bench |
| UNCLEAR | Unclear or uncertain behaviour |

The Ethogram is not intended to be permanently fixed.

Researchers should be able to:

- Add new categories.
- Remove categories.
- Rename behavioural codes.
- Edit definitions.
- Change category colours.
- Assign keyboard shortcuts.
- Reclassify behavioural categories.

#### Behavioural Event Structure

Each event may contain:

| Field | Description |
|---|---|
| Event ID | Unique event identifier |
| Project ID | Associated project |
| Video ID | Source recording |
| Segment ID | Associated spatial segment |
| Subject ID | Associated research subject |
| Track ID | Optional associated track |
| Behaviour Code | Selected behavioural category |
| Start Timestamp | Event beginning |
| End Timestamp | Event ending |
| Confidence | Prediction or assessment confidence |
| Annotator | Responsible annotator |
| Validation Status | Review and approval state |
| Notes | Additional research information |

A SOCIAL event may involve multiple subjects and therefore requires a representation of relationships between behavioural events and participating subjects.

SOCIAL and GROUP must have separate operational definitions to prevent conceptual ambiguity in research datasets.

### 4.10 Timeline and Temporal Analysis

The timeline module provides a temporal representation of behavioural events.

Planned capabilities:

- Display behavioural events along the video timeline.
- Organise annotations by Subject ID.
- Show different behavioural categories using distinct colours.
- Edit event start and end times.
- Move and resize events.
- Delete events.
- Navigate directly to event timestamps.
- Compare behavioural activities across subjects.
- Synchronise timeline navigation with video playback.

The timeline is intended to become one of the main interfaces for reviewing and validating annotations.

### 4.11 Human-in-the-Loop Machine Learning

UBAAS includes a dedicated Human-in-the-Loop Behaviour Learning Engine.

The purpose of this subsystem is to connect researcher-approved behavioural annotations with controlled machine learning workflows.

Its responsibilities include:

- Collect approved annotations.
- Generate training datasets.
- Organise training samples.
- Evaluate model predictions.
- Identify uncertain predictions.
- Manage review queues.
- Incorporate approved corrections.
- Track model versions.
- Support controlled model updates.

A fundamental rule applies:

**Only researcher-approved annotations may be incorporated into the approved ground-truth training dataset.**

Unreviewed predictions must not silently become ground truth.

### 4.12 Active Learning

Active learning is intended to reduce annotation effort by identifying samples that are most valuable for researcher review.

Potential selection strategies include:

- Uncertainty sampling.
- Confidence-based selection.
- Prediction disagreement.
- Diversity-based sampling.
- Class imbalance analysis.
- Underrepresented behavioural categories.

The system should prioritise observations where researcher feedback is expected to improve model performance.

### 4.13 Behaviour Model Training and Evaluation

The behaviour learning subsystem is designed to support multiple model families.

Planned technologies and approaches include:

- PyTorch
- TorchVision
- YOLO-based methods
- YOLO-Pose
- VideoMAE and VideoMAE V2
- Temporal action recognition models
- Scikit-learn

No model should be considered suitable for research deployment merely because it has completed training.

Model evaluation must be conducted using independent validation and test datasets.

Relevant evaluation metrics may include:

- Precision
- Recall
- F1-score
- Confusion Matrix
- Per-class performance
- Generalisation across videos and locations

Training, validation, and test splits must avoid leakage between highly related samples.

Where appropriate, splitting should occur at video, person, or independent observation-range level rather than randomly distributing neighbouring frames.

### 4.14 Research Analysis and Visualisation

UBAAS aims to provide analytical tools for investigating pedestrian behaviour and spatial usage.

Planned research capabilities include:

- Behaviour frequency analysis.
- Behaviour duration analysis.
- Subject-level activity analysis.
- Location-based comparisons.
- Temporal activity patterns.
- Pedestrian movement analysis.
- Trajectory comparison.
- Spatial activity distribution.
- Group interaction analysis.
- Annotation quality assessment.
- Research summary generation.

Analytical outputs should preserve their relationships with the underlying videos, subjects, locations, and annotations.

### 4.15 Data Validation and Export

The platform is intended to support research-oriented data quality control.

Validation checks may include:

- Missing timestamps.
- Invalid event durations.
- Duplicate annotations.
- Overlapping events.
- Unassigned tracks.
- Uncertain identities.
- Incomplete trajectories.
- Missing spatial segment associations.
- Invalid behavioural codes.
- Inconsistent project references.

Planned export formats:

- CSV
- XLSX
- JSON
- Annotated video
- Research summary reports

The export system should support structured datasets suitable for further statistical analysis and academic research.

---

## 5. End-to-End Research Workflow

UBAAS is designed around a complete workflow that transforms original video recordings into validated research datasets.

### Step 1 — Create a Research Project

The researcher creates a project and defines its basic metadata, research description, and organisational structure.

### Step 2 — Import Video Recordings

Original video files are registered in the system.

UBAAS extracts technical metadata and associates each recording with its corresponding research project.

### Step 3 — Define Spatial Segments

The researcher defines the locations represented in each recording and associates them with appropriate temporal intervals.

### Step 4 — Process Video Frames

The video processing subsystem extracts or retrieves frames while preserving their relationship with the original recording timestamps.

### Step 5 — Detect Pedestrians

The detection subsystem generates candidate pedestrian observations for individual frames.

Each detection includes bounding box coordinates, class information, and confidence.

### Step 6 — Track Pedestrians

The tracking subsystem associates detections across frames and generates movement trajectories.

### Step 7 — Review Tracks and Identities

The researcher inspects tracking results, corrects errors, and reviews potential identity relationships.

### Step 8 — Create and Review Behavioural Annotations

Researchers annotate pedestrian activities manually or review AI-generated behavioural predictions.

### Step 9 — Validate Research Data

The system identifies incomplete, inconsistent, or uncertain observations for correction.

### Step 10 — Approve Training Data

Approved annotations are incorporated into controlled training datasets.

### Step 11 — Train and Evaluate Models

Machine learning models are trained and evaluated using appropriate dataset partitions and research metrics.

### Step 12 — Conduct Research Analysis

Validated data are used to investigate temporal, spatial, behavioural, and trajectory-related research questions.

### Step 13 — Export Results

Researchers export structured datasets and analytical reports for further statistical analysis, publication, and collaboration.

---

## 6. System Architecture

UBAAS follows a **modular monolithic architecture**.

The application is intended to run as an integrated desktop system while maintaining clear boundaries between its functional modules.

This architectural approach provides modularity without introducing the operational complexity of a distributed microservices architecture.

### 6.1 Architectural Principles

The architecture follows these principles:

1. Separation of concerns.
2. Independent and replaceable AI components.
3. Clear interfaces between modules.
4. Database access through dedicated repositories.
5. Business logic implemented in service layers.
6. Independent testing of core processing components.
7. Separation between the graphical interface and processing logic.
8. Controlled integration between automated and manually validated data.

### 6.2 Main Architectural Layers

**Presentation Layer**

Responsible for desktop interaction, user workflows, visualisation, and annotation interfaces.

Technology: PySide6.

**Application and Service Layer**

Coordinates application operations and connects the user interface with domain modules.

**Domain and Processing Layer**

Contains the main research and processing logic, including video processing, detection, tracking, annotation, and learning.

**Data Access Layer**

Provides database models, repositories, database sessions, and migration management.

**Storage Layer**

Maintains original videos, derived media, model files, datasets, and other large research assets outside the relational database.

### 6.3 High-Level Architecture

```mermaid
flowchart TB
    UI["Desktop Application - PySide6"]

    UI --> APP["Application and Service Layer"]

    APP --> VM["Video Management"]
    APP --> DET["Pedestrian Detection"]
    APP --> TRK["Multi-Object Tracking"]
    APP --> SUB["Subject Management"]
    APP --> ANN["Behavioural Annotation"]
    APP --> ANA["Research Analysis"]

    VM --> MEDIA["Video Processing and Media Storage"]
    DET --> TRK
    TRK --> SUB
    SUB --> ANN

    ANN --> HIL["Human-in-the-Loop Learning"]
    HIL --> AL["Active Learning"]
    AL --> TRAIN["Model Training and Evaluation"]

    VM --> DAL["Repository and Data Access Layer"]
    DET --> DAL
    TRK --> DAL
    SUB --> DAL
    ANN --> DAL
    ANA --> DAL

    DAL --> DB[("PostgreSQL Database")]
    MEDIA --> FS["File and Media Storage"]
    TRAIN --> MS["Model and Dataset Storage"]
```

The diagram represents the intended logical architecture. Individual integrations are introduced incrementally during development.

---

## 7. Module Responsibilities and Boundaries

Each module has a defined responsibility.

| Module | Primary Responsibility |
|---|---|
| GUI | User interaction and visualisation |
| Video Management | Video registration and metadata |
| Video Processing | Playback, frame extraction, timestamps |
| Spatial Segmentation | Location and observation intervals |
| Detection | Frame-level object detection |
| Tracking | Detection association and trajectory generation |
| Subject Management | Research identity management |
| Re-Identification | Candidate identity matching |
| Trajectory Management | Trajectory inspection and correction |
| Annotation | Behavioural event management |
| Ethogram | Behaviour category configuration |
| Timeline | Temporal annotation visualisation |
| Review Queue | Human validation of uncertain outputs |
| Active Learning | Selection of informative samples |
| Model Training | Training and model evaluation |
| Research Analysis | Statistical and spatial analysis |
| Database | Persistent structured data |
| Export | Research data and report generation |

### 7.1 Detection and Tracking Separation

Detection and tracking are separate processing responsibilities.

Detection identifies objects within individual frames.

Tracking associates detections across frames.

A detection must not independently generate a persistent Track ID or Subject ID.

### 7.2 Track and Subject Separation

A Track represents a movement trajectory over a defined time interval.

A Subject represents a research-level identity.

Multiple tracks may be associated with the same subject, but only through an explicit identity relationship and the appropriate researcher review process.

### 7.3 AI Predictions and Approved Annotations

The system distinguishes between:

- Automatically generated predictions.
- Researcher-reviewed predictions.
- Manually created annotations.
- Researcher-approved ground-truth observations.

This distinction is essential for preserving the scientific validity of training datasets.

---

## 8. Technology Stack

UBAAS uses Python-based technologies selected for their compatibility with desktop software development, computer vision, database management, and machine learning research.

| Component | Technology | Purpose |
|---|---|---|
| Programming Language | Python 3.11+ | Core development |
| Desktop GUI | PySide6 | Desktop application |
| Video Processing | OpenCV | Frame processing |
| Video Utilities | FFmpeg / FFprobe | Video handling and metadata |
| Numerical Processing | NumPy | Image and numerical operations |
| Database | PostgreSQL | Persistent structured data |
| ORM | SQLAlchemy 2.0 | Database interaction |
| Migrations | Alembic | Schema versioning |
| Data Analysis | Pandas | Structured data analysis |
| Visualisation | Matplotlib | Research plots |
| Timeline | PyQtGraph or equivalent | Temporal visualisation |
| Object Detection | Ultralytics YOLO | Planned detection backend |
| Object Tracking | ByteTrack / BoT-SORT | Planned tracking backends |
| Deep Learning | PyTorch | Model development |
| Computer Vision | TorchVision | Vision utilities |
| Re-Identification | OSNet or compatible | Planned identity suggestions |
| Active Learning | Scikit-learn / PyTorch | Sample selection |
| Experiment Tracking | MLflow | Model experiment management |
| Data Export | OpenPyXL | Excel generation |
| Database Deployment | Docker Compose | Planned development environment |
| Testing | pytest | Automated testing |

The stack may evolve as the research and engineering requirements become clearer.

The architecture should avoid unnecessary dependencies between independent modules.

---

## 9. Database Architecture and Data Management

PostgreSQL is the primary relational database.

SQLAlchemy 2.0 is used for object-relational mapping, while Alembic manages database schema changes.

The database is intended to store structured research information, relationships, metadata, annotations, and processing records.

Large media files should remain in file-based storage rather than being stored as database binary objects.

### 9.1 Planned Core Database Entities

| Entity | Description |
|---|---|
| Projects | Research project information |
| Videos | Video metadata and project relationships |
| Spatial Segments | Location and temporal segments |
| Subjects | Research-level pedestrian identities |
| Tracks | Temporally defined pedestrian trajectories |
| Detections | Frame-level detection observations |
| Bounding Boxes | Spatial coordinates of detected objects |
| Behavioural Events | Structured behavioural annotations |
| Annotation Revisions | Annotation modification history |
| Model Runs | Model execution records |
| Model Versions | Model version information |
| Predictions | AI-generated outputs |
| Training Datasets | Approved dataset definitions |
| Training Samples | Dataset sample records |
| Review Queue | Items awaiting researcher review |

The exact table structure may evolve during implementation.

### 9.2 Data Relationships

The intended logical relationships include:

- A project contains multiple videos.
- A video may contain multiple spatial segments.
- A video contains multiple tracks.
- A track may be associated with a subject.
- A track contains multiple frame-level observations.
- A detection belongs to a specific frame.
- A behavioural event belongs to a video and may reference a subject and an optional track.
- A behavioural event may be associated with a spatial segment.
- A social interaction may involve multiple subjects.
- Model predictions are associated with model runs and source observations.
- Approved annotations may contribute to training datasets.

### 9.3 Data Integrity

UBAAS aims to maintain:

- Referential integrity.
- Consistent timestamps.
- Explicit identity relationships.
- Traceable annotation changes.
- Reproducible model outputs.
- Separation of approved and unapproved data.
- Controlled database schema migrations.

JSONB may be used for flexible supplementary metadata when appropriate, but core research relationships should remain explicitly structured.

---

## 10. Video and Timestamp Management

Video recordings are treated as immutable source material.

UBAAS must preserve the relationship between every analytical observation and its original video timestamp.

### 10.1 Original Video Preservation

- Original video files must not be modified.
- Analysis should not require physically splitting the original recordings.
- Logical time intervals should represent spatial and observational segments.
- Derived media should be stored separately.
- Source file references should remain traceable.

### 10.2 Timestamp Requirements

All time-dependent entities should maintain consistent timestamp semantics.

These include:

- Frame timestamps.
- Track start and end times.
- Behavioural event start and end times.
- Spatial segment boundaries.
- Annotation revision times.

Frame indices and timestamps must not be treated as interchangeable.

Where video frame rate or variable-frame-rate encoding affects timestamp calculations, the implementation must use reliable media timing information rather than assuming a perfectly constant frame interval.

---

## 11. Pedestrian Tracking and Identity Management

Tracking is a central component of the analytical workflow.

### 11.1 Track Information

A track may contain:

- Track ID
- Video ID
- Optional Subject ID
- Tracker Name
- Start Timestamp
- End Timestamp
- Tracking Status
- Manual or Automatic Origin
- Trajectory Observations

### 11.2 Frame-Level Tracking Information

Individual observations may contain:

- Frame Number
- Timestamp
- Bounding Box
- Detection Confidence
- Tracking Confidence
- Visibility Status
- Associated Detection Reference

### 11.3 Track Management Operations

The intended system supports:

- Manual trajectory correction.
- Track splitting.
- Track merging.
- Track interruption handling.
- Occlusion management.
- Lost-track review.
- Identity uncertainty management.
- Revision history.
- Undo and redo.

### 11.4 Identity Matching Workflow

A possible Re-Identification result may be represented as:

> Track 014 may belong to Subject 006.

The system presents the candidate relationship to the researcher.

The researcher may confirm, reject, or request further review.

No identity merge should occur solely because an AI model produces a high similarity score.

---

## 12. Behavioural Annotation Framework

The annotation subsystem is designed to support structured, reproducible behavioural observation.

### 12.1 Annotation Types

UBAAS supports two fundamental event types:

**Instantaneous Events**

Events represented by a specific point in time.

**Duration-Based Events**

Events represented by a start and end timestamp.

### 12.2 Annotation Workflow

The intended workflow is:

1. Select a video.
2. Navigate to the observation timestamp.
3. Select a subject or relevant track.
4. Choose a behavioural category.
5. Define the event interval.
6. Add optional notes.
7. Review the annotation.
8. Validate and approve the event.

### 12.3 Annotation Traceability

Annotation revisions should preserve information about:

- Previous values.
- Updated values.
- Annotator identity.
- Modification timestamp.
- Modification reason, when applicable.
- Validation status.

This supports quality control and helps researchers understand how the final dataset was produced.

---

## 13. Human-in-the-Loop Learning Architecture

The learning subsystem connects behavioural annotation with model improvement.

Its architecture follows a controlled feedback cycle.

```mermaid
flowchart TD
    A["AI Behaviour Prediction"] --> B["Confidence and Quality Assessment"]
    B --> C{"Researcher Review Required?"}

    C -->|Yes| D["Review Queue"]
    D --> E["Researcher Correction"]
    E --> F["Validation and Approval"]

    C -->|No| G["Eligible for Review Policy"]

    G --> F
    F --> H{"Approved?"}

    H -->|No| I["Rejected or Pending"]
    H -->|Yes| J["Approved Annotation Dataset"]

    J --> K["Training and Validation"]
    K --> L["Model Evaluation"]
    L --> M{"Performance Acceptable?"}

    M -->|Yes| N["Versioned Model"]
    M -->|No| O["Further Investigation"]

    N --> A
```

The diagram describes the intended learning workflow rather than an already completed implementation.

### 13.1 Review Queue

The Review Queue is intended to contain observations requiring human attention.

Potential reasons include:

- Low prediction confidence.
- Ambiguous behaviour.
- Uncertain identity.
- Tracking interruptions.
- Conflicting model predictions.
- Researcher-requested review.

### 13.2 Training Data Governance

Only approved annotations may become part of the approved ground-truth dataset.

Rejected or unreviewed predictions must remain distinguishable from approved research observations.

### 13.3 Dataset Splitting

Training, validation, and test datasets must be designed to minimise data leakage.

Where relevant, dataset separation should be based on independent videos, subjects, or observation ranges.

Randomly splitting neighbouring frames from the same recording may produce misleading evaluation results.

### 13.4 Model Versioning

The model management subsystem is intended to support:

- Model identifiers.
- Version numbers.
- Training configurations.
- Dataset references.
- Evaluation results.
- Experiment records.
- Model comparison.
- Deployment status.
- Rollback to earlier validated versions.

MLflow is a planned technology for experiment tracking.

---

## 14. Research Evaluation Metrics

UBAAS is intended to support evaluation at multiple levels.

### 14.1 Detection Evaluation

Potential metrics:

- Precision
- Recall
- Average Precision
- Mean Average Precision (mAP)
- Intersection over Union (IoU)

### 14.2 Tracking Evaluation

Potential metrics:

- IDF1
- HOTA
- ID Switches
- Track Fragmentation
- Detection Accuracy
- Association Accuracy

### 14.3 Behaviour Classification Evaluation

Potential metrics:

- Accuracy
- Precision
- Recall
- F1-score
- Per-class F1-score
- Confusion Matrix

### 14.4 Annotation Quality

Potential evaluation methods:

- Inter-annotator agreement.
- Annotation completeness.
- Temporal consistency.
- Identity consistency.
- Behavioural category consistency.
- Review and correction rates.

The choice of evaluation metrics must reflect the research task and the characteristics of the available data.

---

## 15. User Interface Design

UBAAS is intended to provide a desktop interface designed for intensive video inspection and research annotation.

The planned main workspace includes the following components.

### 15.1 Main Workspace Panels

**Video Viewer**

Displays the original video and relevant visual overlays.

**Subjects Panel**

Displays research subjects and their associated information.

**Tracks Panel**

Displays tracking results and track management controls.

**Behaviour Panel**

Provides access to behavioural categories and annotation controls.

**Timeline Panel**

Displays behavioural events and temporal relationships.

**Spatial Segments Panel**

Manages observation locations and their temporal boundaries.

**Review Queue Panel**

Displays uncertain predictions and items requiring researcher approval.

**Research Tools Panel**

Provides validation, quality control, analysis, and export functions.

### 15.2 Visualisation Layers

The video viewer is intended to support independently controlled layers:

- Original video.
- Detection bounding boxes.
- Track identifiers.
- Trajectory lines.
- Behavioural labels.
- Selected-subject highlighting.
- Identity and tracking review indicators.

### 15.3 Annotation Interaction

The interface should support:

- Keyboard shortcuts.
- Timeline navigation.
- Batch annotation.
- Confidence filtering.
- Subject selection.
- Track correction.
- Annotation revision.
- Direct navigation to event timestamps.

The user interface must remain responsive during computationally intensive operations.

---

## 16. Software Architecture and Project Structure

UBAAS follows a modular project structure that separates graphical interfaces, processing logic, database access, and research functionality.

The intended structure is:

```text
UBAAS/
│
├── src/
│   │
│   ├── gui/
│   │   ├── main_window.py
│   │   ├── widgets/
│   │   ├── panels/
│   │   └── dialogs/
│   │
│   ├── video/
│   │   ├── metadata.py
│   │   ├── playback.py
│   │   ├── frame_extractor.py
│   │   └── timestamp_navigation.py
│   │
│   ├── detection/
│   │   ├── models.py
│   │   ├── interfaces.py
│   │   ├── exceptions.py
│   │   ├── detector_service.py
│   │   └── yolo_detector.py
│   │
│   ├── tracking/
│   │   ├── models.py
│   │   ├── interfaces.py
│   │   ├── tracker_service.py
│   │   ├── bytetrack.py
│   │   └── botsort.py
│   │
│   ├── annotation/
│   │   ├── models.py
│   │   ├── services.py
│   │   ├── ethogram.py
│   │   └── validation.py
│   │
│   ├── learning/
│   │   ├── datasets/
│   │   ├── active_learning/
│   │   ├── training/
│   │   ├── evaluation/
│   │   └── model_registry/
│   │
│   ├── database/
│   │   ├── models.py
│   │   ├── repositories/
│   │   ├── connection.py
│   │   └── session.py
│   │
│   ├── services/
│   ├── config/
│   └── utils/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── system/
│
├── alembic/
├── scripts/
├── docs/
├── models/
├── data/
│
├── requirements.txt
├── alembic.ini
├── docker-compose.yml
├── .gitignore
└── README.md
```

**Note:** This is the intended logical structure. The actual repository may contain fewer directories and files while development is in progress. New modules should be introduced only when their functionality is required.

### 16.1 Directory Responsibilities

| Directory | Responsibility |
|---|---|
| `src/gui/` | Desktop interface |
| `src/video/` | Video management and processing |
| `src/detection/` | Object detection |
| `src/tracking/` | Multi-object tracking |
| `src/annotation/` | Behavioural annotation |
| `src/learning/` | Machine learning workflows |
| `src/database/` | Database models and repositories |
| `src/services/` | Application-level coordination |
| `src/config/` | Application configuration |
| `tests/` | Automated testing |
| `alembic/` | Database migrations |
| `scripts/` | Development and maintenance scripts |
| `docs/` | Technical and research documentation |
| `models/` | Model-related assets and configurations |
| `data/` | Local development and research data |

Large datasets and original research videos should not be committed to the source repository.

---

## 17. Development Roadmap

UBAAS is being developed incrementally.

Each development phase is divided into smaller implementation stages with defined responsibilities, testing requirements, and integration criteria.

The roadmap distinguishes between the functional objectives of the application and the engineering stages required to implement them.

### Phase 1 — Functional MVP and Database Foundation

**Objective:** Establish the fundamental application architecture and enable researchers to manage projects, videos, subjects, tracks, and manual behavioural annotations.

Main objectives:

- Establish the Python application structure.
- Implement database configuration.
- Integrate PostgreSQL.
- Implement SQLAlchemy models.
- Establish repository and service layers.
- Implement project management.
- Implement video registration.
- Extract video metadata.
- Implement video playback.
- Implement frame navigation.
- Implement timestamp navigation.
- Define spatial segments.
- Support manual subject creation.
- Support manual track creation.
- Implement basic behavioural annotation.
- Establish the initial Ethogram.
- Implement basic timeline functionality.
- Support structured data export.

**Expected outcome:** A functional research application capable of managing video-based observations and manual behavioural annotations.

### Phase 2 — Pedestrian Detection and Multi-Object Tracking

**Objective:** Introduce AI-assisted pedestrian detection and automated trajectory generation.

Main objectives:

- Design a model-independent Detection architecture.
- Implement structured detection data models.
- Define detector interfaces.
- Integrate YOLO.
- Implement detection confidence filtering.
- Implement bounding box visualisation.
- Introduce detection persistence.
- Define tracking interfaces.
- Integrate ByteTrack.
- Integrate BoT-SORT.
- Support tracker configuration.
- Generate Track IDs.
- Associate detections across frames.
- Implement tracking evaluation.
- Support tracking corrections.

**Expected outcome:** Automated pedestrian detection and tracking with researcher-inspectable outputs.

### Phase 3 — Advanced Track and Identity Management

**Objective:** Improve tracking reliability and introduce research-level identity management.

Main objectives:

- Implement track management.
- Support trajectory visualisation.
- Implement manual trajectory correction.
- Support track splitting.
- Support approved track merging.
- Introduce occlusion management.
- Handle lost and interrupted tracks.
- Implement track revision history.
- Introduce Subject ID management.
- Integrate person Re-Identification.
- Generate candidate identity matches.
- Implement identity review workflows.
- Preserve explicit researcher confirmation.

**Expected outcome:** A more reliable pedestrian identity and trajectory management system.

### Phase 4 — Behaviour Learning and Human-in-the-Loop AI

**Objective:** Introduce AI-assisted behavioural annotation and controlled model improvement.

Main objectives:

- Implement the Human-in-the-Loop Behaviour Learning Engine.
- Define prediction data structures.
- Introduce prediction confidence assessment.
- Implement Review Queue.
- Support researcher approval and rejection.
- Create approved training datasets.
- Implement Active Learning.
- Integrate behaviour recognition models.
- Support model training.
- Implement model evaluation.
- Introduce MLflow experiment tracking.
- Implement model version management.
- Support model rollback.
- Establish leakage-resistant dataset splitting.

**Expected outcome:** A researcher-supervised learning environment in which validated observations support controlled model improvement.

### Phase 5 — Research Analysis and Reporting

**Objective:** Provide comprehensive tools for investigating pedestrian behaviour and urban public space usage.

Main objectives:

- Behaviour frequency analysis.
- Behaviour duration analysis.
- Subject-level analysis.
- Spatial segment comparisons.
- Temporal analysis.
- Trajectory analysis.
- Social interaction analysis.
- Research-oriented visualisations.
- Annotation quality assessment.
- Data consistency validation.
- Structured dataset export.
- Research summary generation.
- Support reproducible analytical workflows.

**Expected outcome:** A research-oriented platform capable of transforming validated video observations into structured analytical results.

---

## 18. Engineering Implementation Progress

The application-level roadmap above describes the intended functional evolution of UBAAS.

The engineering implementation is also organised into smaller, independently testable stages.

### Current Engineering Structure

| Engineering Stage | Focus |
|---|---|
| Phase 1 | Database foundation |
| Phase 2 | Annotation data architecture |
| Phase 3 | Media data architecture |
| Phase 4 | Video processing foundation |
| Phase 5 | Video management and navigation |
| Phase 6 | Pedestrian detection and tracking foundation |

### Phase 6 — Detailed Development Stages

**6.1 — Detection Architecture**

- 6.1.1 Detection Data Models
- 6.1.2 Detector Interface
- 6.1.3 Detection Exceptions
- 6.1.4 Detection Service
- 6.1.5 Detection Unit Tests
- 6.1.6 Architecture Integration Review

**6.2 — Detector Integration**

- YOLO integration.
- Model loading.
- Inference configuration.
- Confidence and class filtering.
- Device selection.
- Inference error handling.

**6.3 — Detection Data Management**

- Detection persistence design.
- Frame-level observation storage.
- Bounding box relationships.
- Detection repository.
- Database migrations.
- Integration testing.

**6.4 — Multi-Object Tracking**

- Tracker interface.
- Tracker data models.
- ByteTrack integration.
- BoT-SORT integration.
- Detection-to-track association.

**6.5 — Track Management**

- Track lifecycle.
- Track creation and termination.
- Track metadata.
- Track persistence.
- Tracking result validation.

**6.6 — Detection and Tracking Integration Tests**

- End-to-end processing tests.
- Detection and tracking consistency.
- Video integration.
- Performance and reliability checks.

Each engineering stage should be completed and tested before dependent development proceeds.

---

## 19. Testing and Quality Assurance

Testing is an essential part of UBAAS development.

Every module should be independently testable, and integration should be performed incrementally.

### 19.1 Unit Testing

Unit tests validate individual components without requiring the complete application.

Examples:

- Bounding box validation.
- Detection result validation.
- Detector interface behaviour.
- Timestamp calculations.
- Repository operations.
- Annotation validation.
- Behavioural category management.

### 19.2 Integration Testing

Integration tests validate interactions between modules.

Examples:

- Video processing and frame extraction.
- Detection and tracking.
- Tracking and database persistence.
- Subject and track relationships.
- Annotation and spatial segment associations.
- Approved annotations and training dataset generation.

### 19.3 System Testing

System testing evaluates the integrated application.

Examples:

- Project creation.
- Video import.
- Video playback.
- Annotation workflows.
- Timeline synchronisation.
- Data export.
- Research data consistency.

### 19.4 Research Quality Assurance

Beyond conventional software testing, UBAAS requires research-oriented validation.

The system should help identify:

- Incomplete observations.
- Incorrect timestamps.
- Duplicate annotations.
- Invalid subject-track associations.
- Uncertain identity assignments.
- Inconsistent behavioural labels.
- Potential data leakage.
- Unreliable model predictions.

Passing software tests does not automatically establish the scientific validity of a research dataset or machine learning model. Those require appropriate research evaluation.

---

## 20. Installation and Development Environment

UBAAS is developed using Python 3.11 or later.

The following instructions describe the intended development setup. Exact database credentials and configuration options should follow the current project settings.

### 20.1 Prerequisites

Required development tools:

- Python 3.11+
- PostgreSQL
- Git
- FFmpeg
- FFprobe

Docker and Docker Compose may be used for the database development environment where configured.

### 20.2 Clone the Repository

```bash
git clone <REPOSITORY_URL>
cd UBAAS
```

### 20.3 Create a Virtual Environment

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 20.4 Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 20.5 Configure PostgreSQL

Create or configure the PostgreSQL database according to the application's database settings.

Database credentials and connection parameters must be configured using the project's supported configuration mechanism.

Sensitive credentials must not be committed to Git.

### 20.6 Database Migrations

Where the Alembic configuration is available:

```bash
alembic upgrade head
```

### 20.7 Run Tests

Run the complete test suite:

```bash
python -m pytest tests/ -v
```

Run tests in quiet mode:

```bash
python -m pytest tests/ -q
```

Run a specific test file:

```bash
python -m pytest tests/test_detection_models.py -v
```

### 20.8 Run the Application

The application entry point and launch command are maintained as part of the evolving application structure.

Refer to the current repository entry point and project documentation for the supported launch procedure.

---

## 21. Development Workflow and Contribution Guidelines

UBAAS follows an incremental development process.

Each new component should be implemented, tested, and reviewed before being integrated into subsequent modules.

### 21.1 Development Principles

- Maintain clear module boundaries.
- Avoid unnecessary dependencies.
- Keep AI frameworks outside generic domain models.
- Use type hints where appropriate.
- Follow consistent naming conventions.
- Write meaningful documentation.
- Provide automated tests for new functionality.
- Preserve backward compatibility where possible.
- Use database migrations for schema changes.
- Keep large datasets and model weights outside Git.
- Document architectural decisions.

### 21.2 Implementation Workflow

The recommended workflow for each development stage is:

1. Review the existing architecture.
2. Define the scope and requirements.
3. Design the component interfaces.
4. Implement the functionality.
5. Write unit tests.
6. Run relevant integration tests.
7. Fix identified problems.
8. Review compatibility with existing modules.
9. Commit changes.
10. Update documentation.

A stage should not be considered complete merely because its code has been written.

Completion requires successful tests and compatibility with the established architecture.

### 21.3 Git Workflow

Each completed implementation stage should be committed independently.

Example:

```bash
git add .
git commit -m "Implement detection data models"
git push
```

Commit messages should describe the implemented functionality clearly.

---

## 22. Research Data Integrity, Privacy, and Reproducibility

UBAAS is designed for research involving recordings of people in public urban environments.

Consequently, privacy, ethical research practice, and data governance must be considered throughout development and deployment.

### 22.1 Original Data Preservation

Original recordings should remain unchanged.

All derived information should maintain a traceable relationship with its source recording.

### 22.2 Identity Separation

Track IDs and Subject IDs must remain separate.

AI-based identity suggestions must not automatically establish research identities.

### 22.3 Annotation Provenance

Annotation history should be maintained so that researchers can determine:

- Who created an annotation.
- When it was created.
- Whether it was manually created or AI-generated.
- Whether it was modified.
- Whether it was approved.
- Which changes were applied.

### 22.4 Training Data Governance

Only approved research annotations should be used as ground-truth training data.

Training datasets should maintain references to their source annotations and the versions used during model development.

### 22.5 Privacy and Ethical Considerations

Deployment must follow applicable research ethics requirements, institutional policies, and data protection regulations.

Depending on the research context, appropriate measures may include:

- Access control.
- Secure storage.
- Data retention policies.
- Restrictions on personally identifiable information.
- Video anonymisation where required.
- Controlled sharing of research datasets.
- Documented research consent and legal basis where applicable.

UBAAS is a research analysis tool and does not independently establish legal or ethical permission to process a particular recording.

### 22.6 Reproducibility

Research outputs should be traceable to:

- Source videos.
- Spatial segments.
- Annotation versions.
- Model versions.
- Training datasets.
- Evaluation configurations.
- Analysis parameters.

This is essential for reliable academic research and reproducible results.

---

## 23. Intended Research Applications

UBAAS is intended to support research in several related fields.

### Urban Studies

- Public space usage.
- Urban activity patterns.
- Pedestrian presence.
- Spatial behaviour.

### Urban Design and Architecture

- Pedestrian movement in designed environments.
- Public space utilisation.
- Activity distribution.
- Human-environment interaction.

### Transport and Mobility Research

- Pedestrian movement patterns.
- Walking and stopping behaviour.
- Pedestrian flow.
- Movement characteristics.

### Behavioural and Social Research

- Social interactions.
- Group activities.
- Waiting behaviour.
- Stationary activities.
- Behavioural observation.

### Computer Vision and Machine Learning

- Pedestrian detection.
- Multi-object tracking.
- Person Re-Identification.
- Temporal action recognition.
- Behaviour classification.
- Human-in-the-loop learning.
- Active learning.

---

## 24. Expected Long-Term Outcomes

The long-term objective is to establish UBAAS as a comprehensive research platform that combines:

1. Reliable video management.
2. Automated pedestrian detection.
3. Multi-object tracking.
4. Research-level identity management.
5. Editable pedestrian trajectories.
6. Structured behavioural annotation.
7. Human-supervised AI predictions.
8. Validated machine learning datasets.
9. Active learning and model improvement.
10. Temporal and spatial research analysis.
11. Reproducible data export and reporting.

The platform should remain extensible so that researchers can introduce new behavioural categories, computer vision models, tracking algorithms, research methods, and analytical procedures without redesigning the entire system.

---

## 25. Current Development Status

UBAAS is under active development.

The initial software foundation and several core components have been established.

The development has progressed through database, annotation data architecture, media data architecture, video processing, and video management stages.

The current engineering focus is Phase 6: Pedestrian Detection and Tracking.

The Detection Architecture is being developed incrementally, beginning with model-independent data structures, detector interfaces, exception handling, and service-layer design.

AI-based detection and tracking integrations, advanced identity management, behaviour learning, and research analysis remain part of the broader development roadmap and should be considered planned until their implementation and testing are completed.

For the latest implementation status, consult the repository history, test suite, and development documentation.

---

## 26. Project Scope and Design Philosophy

UBAAS is not designed to be limited to a single detection model, tracking algorithm, behavioural classification framework, or research dataset.

Its architecture aims to support future extensions while preserving the consistency of existing research data.

The platform prioritises:

- Modularity over unnecessary complexity.
- Researcher control over automatic decisions.
- Data traceability over opaque processing.
- Validated observations over unreviewed predictions.
- Reproducibility over undocumented workflows.
- Extensibility over model-specific implementation.
- Research reliability over superficial automation.

These principles guide both the current implementation and future development.

---

## 27. License

The project license is currently **To Be Determined**.

Until a license is formally selected and added to the repository, no open-source redistribution or usage permissions should be assumed.

---

## 28. Acknowledgements and Future Contributions

UBAAS is being developed as an evolving research and software engineering project.

Future contributions may involve:

- Computer vision.
- Pedestrian tracking.
- Behavioural science.
- Urban analytics.
- Machine learning.
- Database engineering.
- Desktop application development.
- Research data management.

The long-term vision is to establish a reliable and extensible platform that supports interdisciplinary research into human behaviour and the use of urban public spaces.

---

**UBAAS — Urban Behaviour Analysis and Annotation System**

*AI proposes. Researchers validate. Knowledge improves.*

---

## 29. Complete Engineering Development Roadmap — Phase 1 to Phase 23

This supplementary roadmap expands the engineering implementation into 23 phases. It does not replace the five functional phases in Section 17 or the earlier Phase 6 breakdown in Section 18. The expanded engineering numbering separates tracking, identity management and subsequent research modules into independent phases. Earlier Phase 6.4–6.6 responsibilities are carried forward into the tracking and integration phases below. The phases describe planned work and acceptance targets, not a declaration that all functionality has been implemented.

Each phase requires review of existing code, implementation, automated testing, compatibility checks, documentation and researcher or developer acceptance before dependent work proceeds. Existing working functionality should be retained rather than rewritten unnecessarily.

### 29.1 Phase Overview

| Phase | Engineering focus |
|---|---|
| 1 | Database Foundation |
| 2 | Annotation Data Architecture |
| 3 | Media Data Architecture |
| 4 | Video Processing Foundation |
| 5 | Video Management and Navigation |
| 6 | Pedestrian Detection |
| 7 | Tracking Architecture |
| 8 | Tracking Evaluation and Optimisation |
| 9 | Person Re-Identification |
| 10 | Subject and Track Management |
| 11 | Trajectory Analysis |
| 12 | Behaviour Annotation Architecture |
| 13 | Manual Annotation Tools |
| 14 | Behaviour Recognition Models |
| 15 | Human-in-the-Loop Learning |
| 16 | Dataset and Data Management |
| 17 | Spatial and Temporal Analysis |
| 18 | GUI Integration |
| 19 | Database Integration |
| 20 | Export and Reporting |
| 21 | Quality Assurance and System Testing |
| 22 | Deployment and Documentation |
| 23 | Research Validation and Publication |

### Phase 1 — Database Foundation

**Objective:** Establish reliable persistent storage.

**Implementation stages:**

- **1.1** — Project setup and configuration.
- **1.2** — PostgreSQL and Docker Compose configuration.
- **1.3** — SQLAlchemy engine and sessions.
- **1.4** — Core project models and repositories.
- **1.5** — Alembic migrations.
- **1.6** — Transaction and database tests.

**Expected outcome and acceptance target:** A tested database foundation with reproducible migrations. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 2 — Annotation Data Architecture

**Objective:** Establish structured research annotations.

**Implementation stages:**

- **2.1** — Subject and track domain models.
- **2.2** — Behaviour categories and initial Ethogram.
- **2.3** — Behavioural event models and participant relationships.
- **2.4** — Annotation repositories and services.
- **2.5** — Timestamp and relationship validation.
- **2.6** — Annotation tests.

**Expected outcome and acceptance target:** Structured manual annotation data with explicit research identities. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 3 — Media Data Architecture

**Objective:** Establish immutable media references.

**Implementation stages:**

- **3.1** — Video metadata models.
- **3.2** — Video and project relationships.
- **3.3** — Spatial segment models.
- **3.4** — Media storage paths.
- **3.5** — Repository and migration integration.
- **3.6** — Data integrity tests.

**Expected outcome and acceptance target:** Traceable video and location records without storing media blobs. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 4 — Video Processing Foundation

**Objective:** Provide reliable access to original video frames.

**Implementation stages:**

- **4.1** — OpenCV and FFprobe integration.
- **4.2** — Metadata extraction.
- **4.3** — Frame decoding.
- **4.4** — Timestamp semantics and variable-frame-rate handling.
- **4.5** — Processing exceptions.
- **4.6** — Unit tests.

**Expected outcome and acceptance target:** A tested video processing layer preserving source timing. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 5 — Video Management and Navigation

**Objective:** Provide video registration and inspection workflows.

**Implementation stages:**

- **5.1** — Video import service.
- **5.2** — Storage and duplicate handling.
- **5.3** — Playback controls.
- **5.4** — Frame stepping and seeking.
- **5.5** — Spatial segment creation and editing.
- **5.6** — Session recovery and integration tests.

**Expected outcome and acceptance target:** Video management and navigation with logical spatial segments. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 6 — Pedestrian Detection

**Objective:** Integrate replaceable pedestrian detection backends.

**Implementation stages:**

#### 6.1 — Detection Architecture

- 6.1.1 — Detection Data Models
- 6.1.2 — Detector Interface
- 6.1.3 — Detection Exceptions
- 6.1.4 — Detection Service
- 6.1.5 — Detection Unit Tests
- 6.1.6 — Architecture Integration Review

#### 6.2 — YOLO Detector Integration

- 6.2.1 — YOLO Model Configuration
- 6.2.2 — YOLO Detector Implementation
- 6.2.3 — YOLO Integration Testing

#### 6.3 — Detection Data Management and Evaluation

- Design detection persistence and bounding box relationships.
- Implement repositories, migrations and integration tests.
- Evaluate precision, recall, F1-score and mAP on appropriate reference data.
- Benchmark inference performance and document model configurations.

Preserve original-frame XYXY coordinates, frame indices, timestamps and valid empty detection results when passing observations to tracking.

**Expected outcome and acceptance target:** Frame-level pedestrian observations with original coordinates, timestamps and confidence. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 7 — Tracking Architecture

**Objective:** Associate detections across frames through replaceable trackers.

**Implementation stages:**

- **7.1** — Tracking data models.
- **7.2** — Tracker interface and exceptions.
- **7.3** — Tracking service.
- **7.4** — ByteTrack integration.
- **7.5** — BoT-SORT integration.
- **7.6** — Track lifecycle and empty-frame handling.
- **7.7** — Tracking persistence and integration tests.

**Expected outcome and acceptance target:** Sequential tracking outputs with algorithm IDs distinct from research identities. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 8 — Tracking Evaluation and Optimisation

**Objective:** Measure and improve tracking reliability.

**Implementation stages:**

- **8.1** — Reference tracking datasets.
- **8.2** — IDF1 and HOTA evaluation.
- **8.3** — ID switch and fragmentation analysis.
- **8.4** — Occlusion and lost-track scenarios.
- **8.5** — Tracker comparison and parameter tuning.
- **8.6** — Performance regression tests.

**Expected outcome and acceptance target:** Documented tracking benchmarks and reproducible configurations. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 9 — Person Re-Identification

**Objective:** Generate candidate identity relationships without automatic confirmation.

**Implementation stages:**

- **9.1** — Re-ID interface.
- **9.2** — OSNet or compatible backend.
- **9.3** — Appearance feature extraction.
- **9.4** — Track-level feature aggregation.
- **9.5** — Similarity scoring.
- **9.6** — Candidate review and decision persistence.
- **9.7** — Re-ID evaluation.

**Expected outcome and acceptance target:** Reviewable identity suggestions with recorded researcher decisions. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 10 — Subject and Track Management

**Objective:** Manage research identities and editable track relationships.

**Implementation stages:**

- **10.1** — Subject lifecycle.
- **10.2** — Track lifecycle.
- **10.3** — Track-to-subject assignment and detachment.
- **10.4** — Track split and approved merge.
- **10.5** — Manual bounding box creation and correction.
- **10.6** — Occlusion, lost and uncertain states.
- **10.7** — Revision history and undo/redo.
- **10.8** — Integrity tests.

**Expected outcome and acceptance target:** Researcher-controlled identity and track management. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 11 — Trajectory Analysis

**Objective:** Provide editable and analysable pedestrian trajectories.

**Implementation stages:**

- **11.1** — Trajectory data models.
- **11.2** — Centre-point and direction calculation.
- **11.3** — Entry and exit points.
- **11.4** — Single and multiple trajectory visualisation.
- **11.5** — Point editing and deletion.
- **11.6** — Trajectory revision and recovery.
- **11.7** — Calibration-aware movement analysis.
- **11.8** — Tests.

**Expected outcome and acceptance target:** Traceable trajectories and movement measures with explicit coordinate units. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 12 — Behaviour Annotation Architecture

**Objective:** Establish extensible behavioural event semantics.

**Implementation stages:**

- **12.1** — Behaviour domain interfaces.
- **12.2** — Editable Ethogram definitions and shortcuts.
- **12.3** — Instantaneous and duration-based events.
- **12.4** — Multi-subject events.
- **12.5** — Distinct SOCIAL and GROUP operational definitions.
- **12.6** — Segment association.
- **12.7** — Validation and revision contracts.

**Expected outcome and acceptance target:** A consistent behavioural annotation framework. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 13 — Manual Annotation Tools

**Objective:** Enable researchers to create and correct behavioural observations.

**Implementation stages:**

- **13.1** — Subject and track selection.
- **13.2** — Event creation and editing.
- **13.3** — Timeline event operations.
- **13.4** — Batch annotation and keyboard shortcuts.
- **13.5** — Notes and confidence fields.
- **13.6** — Validation and approval.
- **13.7** — Undo/redo and revision history.
- **13.8** — Workflow tests.

**Expected outcome and acceptance target:** A complete manual annotation workflow suitable for dataset creation. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 14 — Behaviour Recognition Models

**Objective:** Generate candidate behavioural predictions.

**Implementation stages:**

- **14.1** — Model-independent behaviour interface.
- **14.2** — Subject-centred clip and pose extraction.
- **14.3** — Scikit-learn baselines.
- **14.4** — YOLO-Pose and temporal model integration.
- **14.5** — VideoMAE or compatible model experiments.
- **14.6** — Confidence and temporal event generation.
- **14.7** — Per-class evaluation.
- **14.8** — Prediction provenance.

**Expected outcome and acceptance target:** Replaceable behaviour recognition backends with measurable performance. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 15 — Human-in-the-Loop Learning

**Objective:** Connect researcher feedback to controlled model improvement.

**Implementation stages:**

- **15.1** — Review Queue.
- **15.2** — Uncertainty, diversity and importance scoring.
- **15.3** — Accept, reject, change, uncertain and skip actions.
- **15.4** — Approved-label eligibility.
- **15.5** — Active learning experiments.
- **15.6** — Training and evaluation orchestration.
- **15.7** — MLflow tracking.
- **15.8** — Model approval, versioning and rollback.

**Expected outcome and acceptance target:** A controlled feedback loop in which only approved observations become ground truth. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 16 — Dataset and Data Management

**Objective:** Create versioned and reproducible research datasets.

**Implementation stages:**

- **16.1** — Dataset manifests and sample references.
- **16.2** — Approved annotation extraction.
- **16.3** — Clip and pose dataset preparation.
- **16.4** — Video, subject and independent-range splitting.
- **16.5** — Leakage checks.
- **16.6** — Class distribution analysis.
- **16.7** — Dataset versioning and provenance.
- **16.8** — Dataset validation tests.

**Expected outcome and acceptance target:** Versioned datasets with independent evaluation partitions. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 17 — Spatial and Temporal Analysis

**Objective:** Provide research-oriented analysis of validated observations.

**Implementation stages:**

- **17.1** — Behaviour frequency and duration.
- **17.2** — Subject-level summaries.
- **17.3** — Spatial segment comparisons.
- **17.4** — Temporal distributions.
- **17.5** — Trajectory and entry/exit analysis.
- **17.6** — Social interaction analysis.
- **17.7** — Heatmaps and research plots.
- **17.8** — Statistical and coordinate validity checks.

**Expected outcome and acceptance target:** Reproducible spatial, temporal and behavioural analytical outputs. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 18 — GUI Integration

**Objective:** Unify the processing and research modules in a desktop workspace.

**Implementation stages:**

- **18.1** — Main window and video viewer.
- **18.2** — Subjects and Tracks panels.
- **18.3** — Behaviour and Ethogram panels.
- **18.4** — Timeline and spatial segments.
- **18.5** — Review Queue and Research Tools.
- **18.6** — Independent overlay toggles and colours.
- **18.7** — Background processing and progress reporting.
- **18.8** — Keyboard shortcuts and session recovery.
- **18.9** — GUI integration tests.

**Expected outcome and acceptance target:** An integrated responsive PySide6 research workspace. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 19 — Database Integration

**Objective:** Complete persistence and consistency across all modules.

**Implementation stages:**

- **19.1** — Schema and relationship audit.
- **19.2** — Detection and trajectory persistence.
- **19.3** — Behaviour and social interaction persistence.
- **19.4** — Annotation revisions and review decisions.
- **19.5** — Model runs, versions and datasets.
- **19.6** — Transaction boundaries.
- **19.7** — Indexing and query performance.
- **19.8** — Migration and recovery tests.

**Expected outcome and acceptance target:** Consistent end-to-end persistence building on the database foundation. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 20 — Export and Reporting

**Objective:** Produce traceable research deliverables.

**Implementation stages:**

- **20.1** — CSV, XLSX and JSON exporters.
- **20.2** — Subject, behaviour and location summaries.
- **20.3** — Track and trajectory exports.
- **20.4** — Annotated video export.
- **20.5** — Model evaluation reports.
- **20.6** — Original timestamps and project/video/segment identifiers.
- **20.7** — Export schema and consistency tests.

**Expected outcome and acceptance target:** Structured research datasets and reports suitable for downstream analysis. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 21 — Quality Assurance and System Testing

**Objective:** Validate the integrated application and research workflows.

**Implementation stages:**

- **21.1** — Unit and integration regression tests.
- **21.2** — End-to-end workflow tests.
- **21.3** — Missing, duplicate, overlap and invalid timestamp checks.
- **21.4** — Identity and trajectory consistency checks.
- **21.5** — Inter-annotator agreement tools.
- **21.6** — Performance and resource profiling.
- **21.7** — Privacy and security review.
- **21.8** — Recovery and failure tests.

**Expected outcome and acceptance target:** Documented engineering quality and known limitations. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 22 — Deployment and Documentation

**Objective:** Prepare reproducible installation and practical research use.

**Implementation stages:**

- **22.1** — Dependency and environment documentation.
- **22.2** — Database setup and migrations.
- **22.3** — Model asset management.
- **22.4** — Desktop packaging and launch procedures.
- **22.5** — User guide and annotation manual.
- **22.6** — Developer and API documentation.
- **22.7** — Backup and restore instructions.
- **22.8** — Clean-environment installation tests.

**Expected outcome and acceptance target:** A documented, installable research application. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### Phase 23 — Research Validation and Publication

**Objective:** Evaluate scientific contributions with behaviour recognition as the initial research priority.

**Implementation stages:**

- **23.1** — Research questions and literature review.
- **23.2** — Ethics and data governance.
- **23.3** — Operational Ethogram and annotation protocol.
- **23.4** — Dataset collection and independent splits.
- **23.5** — Baselines and methodological experiments.
- **23.6** — Ablation and cross-location generalisation studies.
- **23.7** — Annotation agreement and human review efficiency.
- **23.8** — Reproducibility package.
- **23.9** — Manuscript preparation and venue selection.

**Expected outcome and acceptance target:** Evidence-based research outputs and publication-ready materials where results support the claims. Confirm the applicable unit and integration tests, review the documented outputs against the phase objective, and record unresolved limitations before marking this phase complete.

### 29.2 Development Status and Completion Policy

The repository history, actual source code and latest test results are the authoritative evidence of implementation progress. Roadmap entries alone do not establish completion. Detection configuration and integration must be verified before advancing to dependent tracking work.

### 29.3 Final Deliverable

Upon successful completion and validation of all 23 engineering phases, UBAAS is intended to provide an extensible desktop research platform for video management, pedestrian detection, tracking, researcher-approved identity management, editable trajectories, behavioural annotation, human-in-the-loop learning, spatial and temporal analysis, and reproducible research exports. Scientific validity, operational performance and publication suitability must be established through independent evaluation; software completion does not guarantee publication acceptance.

---

## 30. Engineering Milestone Updates

### Phase 6.2.2 — YOLO Detector Implementation (2026-12-20)

- Added a model-independent YOLO adapter with lazy local-checkpoint loading.
- Added optional dependencies in `requirements-yolo.txt`.
- Preserved original frame coordinates, timing and existing detection interfaces.
- Added 29 mock-backed adapter tests; the combined detection test subset passed (169 tests in the review workspace).
- Full Windows regression testing and real-checkpoint inference remain acceptance gates.
- See [Detection backend documentation](docs/DETECTION.md), [Development log](docs/DEVELOPMENT_LOG.md), and [Changelog](CHANGELOG.md).

Next planned stage: 6.2.3 — YOLO Integration Testing.

### Phase 6.2.3 — YOLO Integration Testing (2026-12-20)

- Added a diagnostic image and video inference CLI with structured JSON and optional annotated PNG output.
- Verified genuine YOLO11n CPU inference on the upstream sample image and a generated constant-frame-rate video.
- Added 13 integration tests (11 offline, 2 explicitly opt-in real-checkpoint tests); the combined relevant detection and video subset passed 239 tests with real weights enabled.
- See [YOLO integration testing](docs/YOLO_INTEGRATION_TESTING.md) and its recorded verification outputs.
- Windows/full database regression and GPU execution remain unverified in the review workspace. Nominal index/FPS timing is not verified PTS for VFR recordings.
- Next: Phase 6.3 — Detection Data Management and Evaluation.

### Phase 6.3.1 — Detection Database Architecture (2026-12-20)

- User-reported Windows regression at Phase 6.2.3: 263 passed in 18.12 s.
- Added `detection_runs`, `detection_frames` and `detections` with model provenance, original frame metadata, explicit timestamp basis, empty-frame support, geometry/confidence validation, uniqueness, indexes and cascading relationships.
- Added Alembic revision `30b6c3d00101` above the unchanged core migration.
- Tested PostgreSQL 16.2 migration upgrade, disposable downgrade/re-upgrade, existing-row retention and schema drift check.
- Added 42 database tests; full review-workspace suite passed **305 tests**, including real YOLO CPU inference.
- The current installation uses the single `requirements.txt`; the historical mention of `requirements-yolo.txt` above reflects the previous milestone and is superseded. No new runtime dependency was added in this phase.
- See [Detection database schema](docs/DETECTION_DATABASE_SCHEMA.md). Repository-based writes and cross-table bounding-box limits are the next step; raw observations are not approved ground truth.
- Next: 6.3.2 — Detection Repository.

### Phase 6.3.2 — Detection Repository (2026-12-20)

- User-reported Windows regression at Phase 6.3.1: 305 passed in 29.12 s.
- Added a caller-transaction-owned repository for detector run creation and atomic per-frame raw-result storage, including zero-detection frames.
- Added model/run consistency, original-frame bounding-box validation, nominal-FPS timestamp checks, explicit PTS/provided timestamp preservation, duplicate rejection and terminal-run protection.
- Added run-scoped, ordered, paginated frame and observation queries, confidence/class/time filters, and reconstruction of the original DetectionResult.
- Added 52 PostgreSQL integration tests; the full review suite passed **357 tests**, including the existing real YOLO CPU inference tests.
- Preserved the existing schema, Alembic head and single requirements.txt without new dependencies. This is the data access layer, not a video inference pipeline or approved annotation service.
- See [Detection repository](docs/DETECTION_REPOSITORY.md).
- Next: 6.3.3 — Detection Persistence Service.

### Phase 6.3.3 — Detection Persistence Service (2026-12-21)

- User-reported Windows regression at Phase 6.3.2: 357 passed in 36.08 s.
- Added a session-factory-owned persistence service, validated run lifecycle (pending/running/completed/failed/cancelled), bounded atomic batches and persisted progress summaries.
- Added model-independent run provenance and a YOLO helper that captures local checkpoint/source SHA-256, configuration and installed runtime versions.
- Added managed run completion, failure and cancellation; previously committed batches remain durable, and unexpected errors propagate.
- Added 44 tests, including genuine YOLO CPU inference persisted and reconstructed from PostgreSQL, plus concurrent writers and terminal-state transition checks. Full review suite: **401 passed**.
- No new dependencies, requirements file or schema migration. Automatic video decoding/inference orchestration, VFR PTS, production throughput and crash recovery remain subsequent work; raw detections are not approved ground truth.
- See [Detection persistence service](docs/DETECTION_PERSISTENCE_SERVICE.md).
- Next: 6.3.4 — Video Detection Pipeline.

### Phase 6.3.4 — Video Detection Pipeline (2026-12-21)

- User-reported Windows regression at Phase 6.3.3: 401 passed in 73.23 s.
- Connected registered video source, sequential frame decoding, model-independent detection, bounded transactional persistence and run lifecycle.
- Added validated start-inclusive/end-exclusive frame selection, relative stride, selected-frame cap, original frame index/nominal-FPS timestamp preservation, source provenance and metadata consistency checks.
- Added committed-progress reporting, cooperative cancellation and error handling with preservation of previously committed batches.
- Added explicit local YOLO CLI for an imported video, final JSON summary and help documentation.
- Added 43 pipeline tests including genuine YOLO sampled-video inference and PostgreSQL persistence; full review suite passed **444 tests**.
- Existing schema and single requirements.txt remain unchanged. VFR PTS, GUI background worker, abrupt-crash recovery, GPU and long-video performance remain unverified or later work. Raw detections remain unapproved predictions.
- See [Video detection pipeline](docs/VIDEO_DETECTION_PIPELINE.md).
- Next: 6.3.5 — Detection Evaluation.

### Phase 6.3.5 — Detection Evaluation (2026-12-21)

- User-reported Windows regression at Phase 6.3.4: 444 passed in 55.15 s.
- Added strict versioned researcher-approved/exhaustive reference JSON, source/video identity and frame-coverage checks, and read-only evaluation of completed detection runs.
- Added deterministic class-aware one-to-one IoU matching, TP/FP/FN, precision/recall/F1, 101-point AP, mAP per IoU and mAP across the default 0.50–0.95 sweep; undefined metrics remain null.
- Added per-class/per-frame metrics, reference/prediction fingerprints, run provenance, JSON report CLI and synthetic known-answer example.
- Added 76 evaluation tests; full review suite passed **520 tests**, including prior genuine YOLO CPU inference/persistence tests. This verifies implementation, not real research accuracy or official COCO benchmark parity.
- No dependency, schema or migration changes. Actual independently approved reference data and subsequent dataset-level evaluation remain research requirements.
- See [Detection evaluation](docs/DETECTION_EVALUATION.md).
- Next: **7.1 — Tracking Data Models** (Phase 7 — Tracking Architecture).

### Phase 7.1 — Tracking Data Models (2026-12-21)

- User-reported Windows regression at Phase 6.3.5: 520 passed in 61.25 s.
- Added model-independent TrackingInput, TrackObservation and TrackingResult, reusing DetectionResult and original-frame XYXY BoundingBox.
- Added explicit detection-associated, predicted and unobserved sources; tentative/tracked/lost/removed lifecycle states and independent proposed visibility.
- Added separate detector/tracker confidence, optional source image, original detection ordinal, exact metadata/association validation, duplicate rejection and empty-frame support.
- Added session-scoped algorithm tracker IDs distinct from UBAAS Track IDs and researcher-approved Subject IDs; no identity assignment or track persistence.
- Added 115 offline data-model tests; full review suite passed **635 tests**, including previous genuine YOLO CPU inference/persistence tests.
- No new dependency or migration. Real tracker algorithms, cross-frame state management, persistence and tracking evaluation are subsequent stages.
- See [Tracking models](docs/TRACKING_MODELS.md) and [Detection/tracking integration](docs/DETECTION_TRACKING_INTEGRATION.md).
- Next: **7.2 — Tracker Interface and Exceptions**.

### Phase 7.2 — Tracker Interface and Exceptions (2026-12-21)

- User-reported Windows regression at Phase 7.1: 635 passed in 49.44 s.
- Added model-independent abstract TrackerInterface with guarded update/reset/close, normalized DetectionResult or TrackingInput input, optional source image capability and strict per-frame output/evidence validation.
- Added automatically generated session tokens on construction and successful reset, reset-required protection after uncertain backend failure, terminal idempotent close and context-manager resource handling.
- Added backend-independent exception hierarchy for input/capability/result, update, reset, lifecycle and resource errors; original typed exceptions/causes are retained.
- Added 92 offline interface and exception tests; full review suite passed **727 tests**, including previous genuine YOLO CPU inference/persistence tests.
- No new dependencies or migrations. Concrete trackers, cross-frame sequence orchestration, real tracking accuracy and persistence remain subsequent work.
- See [Tracker interface](docs/TRACKER_INTERFACE.md).
- Next: **7.3 — Tracking Service**.

### Phase 7.3 — Tracking Service (2026-12-21)

- User-reported Windows regression at Phase 7.2: 727 passed in 58.77 s.
- Added sequential, model-independent TrackingService connecting existing detector output/optional raw-frame detection to TrackerInterface, preserving original frame index, timestamps, dimensions and evidence.
- Added default contiguous sequence and explicit fixed sampling stride, strictly increasing timestamps and stable frame dimensions/detection model name per session; actual empty detections are forwarded, and missing frames are not fabricated.
- Added exclusive tracker ownership, reset-required lifecycle, borrowed detector ownership, lazy input iteration with session-change guards and immutable per-session cumulative progress snapshots.
- Added 86 offline tests plus one opt-in real YOLO CPU to tracking contract-double integration test; full review regression: **814 passed in 28.70 s**, including previous genuine-model tests.
- No dependency, schema or migration changes. Actual MOT, trajectory/track storage, subject assignment, accuracy and long-video performance remain subsequent work.
- See [Tracking service](docs/TRACKING_SERVICE.md).
- Next: **7.4 — ByteTrack Integration**.

### Phase 7.4 — ByteTrack Integration (2026-12-21)

- User-reported Windows regression at Phase 7.3: 814 passed in 24.69 s.
- Implemented ByteTrackConfig and actual Ultralytics BYTETracker adapter consuming existing DetectionResult and returning verified TrackingResult through TrackerInterface and TrackingService.
- Added local tracker ID allocation, original detection ordinal propagation across confidence subsets/class filtering, validated/clipped XYXY estimates, exact original class and detector confidence, and no fabricated tracking confidence.
- Internal ByteTrack high/low score associations, Kalman motion, empty-frame aging, recovery and reset tested with real backend. Only confirmed detection-associated results are emitted; explicit lost/removed/predicted output and lifecycle review remain Phase 7.6.
- Updated the single requirements.txt with lap>=0.5.12,<1 and packaging>=23 (version checking); preserved existing YOLO configuration defaults. ByteTrack tests verified with Ultralytics 8.3.0, 8.3.200 and 8.4.251.
- Added 102 non-weight tests and one opt-in actual YOLO plus actual ByteTrack test. Final full review regression: **917 passed in 34.03 s**.
- No schema or migration changes. Research accuracy, real-video evaluation, BoT-SORT, explicit lifecycle output, persistence and identity review remain subsequent work.
- See [ByteTrack integration](docs/BYTETRACK.md).
- Next: **7.5 — BoT-SORT Integration**.

---

## 31. Research Alignment — Automated Health-Related Behavioural Observation

**Research basis (reviewed 2026-12-21):** [Automating behavioural observation to understand the effects of the environment on health](https://www.findaphd.com/phds/project/?p201308).

This research description informs the scientific priorities of UBAAS independently of any specific institution or supervisory team. Its central application is to measure observable, health-related behaviour in public space at scale and use those observations to evaluate environmental change. Detection, tracking, trajectory analysis and human-supervised annotation are enabling capabilities rather than the final research outcome. UBAAS remains a general-purpose, extensible research platform.

This section adds research acceptance requirements to the existing 23-phase engineering roadmap (Section 29). It does not replace existing objectives, change phase numbering, or claim that the requirements below are implemented or scientifically validated.

### 31.1 MOHAWk-Compatible Observation Profile

The priority research profile is compatibility with MOHAWk (Method for Observing pHysical Activity and Wellbeing), a structured observational instrument. The required domains include physical activity, interaction with other people, and taking notice of the surroundings.

- Retain the existing editable Ethogram. In Phases 12–13, add an optional protocol-specific, versioned profile with operational definitions, coding rules, inclusion/exclusion criteria and mappings from UBAAS event categories to MOHAWk observations. Do not equate the current generic Ethogram with a validated MOHAWk codebook.
- Support simultaneous observations across distinct behavioural dimensions where the protocol permits them; distinguish visible interaction from simple co-presence, and observable indicators of engagement with the surroundings from unobservable attention, intention or emotion.
- Represent the protocol-defined observation unit, target area, time window or sampling scheme, eligibility and uncertainty. Distinguish an observed absence from an unassessable, missing or occluded observation. Include eligible stationary people and other modes of activity, not only people who are moving.
- Produce protocol-compatible counts and summaries without double-counting people across frames or overlapping tracks. Retain the link from each summary to its original video, observation unit and approved annotation version.
- Finalise the exact codebook, observation procedure, activity categories and reference annotation rules only after reviewing the authoritative MOHAWk materials and applicable research papers. This project description alone is not sufficient to specify them.

### 31.2 Study 1 — Development of an Automated Observation System

Build on the existing detection/tracking, behaviour recognition and human-in-the-loop modules to recognise protocol-defined behaviours from permitted, previously recorded and expert-coded video. Preserve both subject-centred visual evidence and relevant scene/group context for spatiotemporal action and interaction recognition.

- In Phase 14, compare existing pose/temporal baselines with adaptable open-source pretrained video foundation models. Consider multimodal language-and-video models as optional experimental backends if they are suitable for the research task. Keep interfaces model-independent; do not make a particular large model or external API a prerequisite.
- Preserve evidence intervals, model/dataset versions and prediction uncertainty. Use the existing review queue for ambiguous and low-confidence cases, with explicit abstention rather than a forced label where the available evidence is insufficient.
- For model development, use approved expert-coded reference observations and document their protocol, eligibility and provenance. Use legitimately accessible existing footage where permitted; availability of external datasets is not assumed.

### 31.3 Study 2 — Independent Validation, Robustness and Bias Assessment

Establish scientific validity against independent expert manual coding, beyond software tests and detection/tracking benchmark scores.

- In Phases 15–16 and 23, reserve an independent expert-coded test partition. Prevent leakage by grouping related footage, subjects, clips and observation sites as appropriate. Do not use the test labels for model fitting, active learning, prompt tuning or threshold selection; seal reference labels and model configurations before the final test.
- Match predictions and references on the protocol-defined observation units. In addition to existing per-class classification measures, implement appropriate agreement and aggregate count/rate error measures (for example, Cohen's kappa where applicable, count MAE and signed bias). Report uncertainty intervals, sample sizes, denominators, missingness and coverage where applicable.
- In Phases 16–17 and 21–23, capture relevant recording context: location, camera viewpoint, crowding/density, illumination and weather. Evaluate held-out locations and reported context strata, analyse errors systematically and examine differences in performance and review burden. Treat unknown contextual attributes explicitly; do not infer sensitive personal traits simply to populate a bias audit.
- Measure predictive uncertainty and calibration where appropriate; assess the accuracy–coverage trade-off under review or abstention. Compare unreviewed automation, researcher-assisted outcomes and independent reference coding on matching units, including correction burden and time saved against manual coding. Define acceptance thresholds and when expert review is required before final testing; do not presume universal reliability.

### 31.4 Study 3 — Real-World Environmental Intervention Evaluation

Use independently validated observation outputs to support a natural-experiment study of an urban environmental change. A key design is measurement at both an intervention site and a matched comparison site, before and after the change. Examples include altered walking or cycling facilities, seating, planting and other public-space improvements.

- In Phases 16–17 and 19–20, support stable site identifiers, intervention metadata and dates, site role (intervention/comparison), study period (before/after), actual recording date/time where available, observation windows, context and recorded effort/exposure. Keep original video-relative timestamps and all existing segment references.
- Export comparable behaviour outcomes by site and period, with protocol-defined counts, proportions or rates, observation denominators and missing/uncertain data indicators. Use equivalent observation definitions and comparable time windows at all sites; retain full analytical provenance.
- In Phase 23, support transparent comparison of change over time between intervention and comparison sites, with appropriate statistical uncertainty and consideration of contextual differences and confounding. A difference-in-differences analysis is one possible downstream method if its design assumptions are justified; it is not prescribed by the project description.
- Interpret the results as changes in observed behaviour relevant to health and public-space use. UBAAS does not diagnose health conditions or establish causal health effects from video alone.

### 31.5 Responsible AI and Reusable Research Outputs

Apply the existing privacy and reproducibility principles (Section 22) to this research profile: minimise personal data collection, retained images and appearance features; use pseudonymous research identifiers scoped to the task, restrict access and sharing, and avoid unnecessary cross-recording identification. Person re-identification remains a separate, optional research capability, not a prerequisite for protocol-level behavioural counts. Process recordings and use local or external model services only within the approved data-governance arrangement.

The publication strategy retains behaviour recognition as its initial priority. Evidence should characterise performance, generalisation, limitations, review effort and the practical value of environmental-intervention analysis. Prepare a reusable software and reproducibility release as a goal, subject to the project licence decision (Section 27) and authorisation for sharing media, labels, model assets and other restricted research data.

### 31.6 Integration with the Existing 23-Phase Roadmap

The following are targeted additions to existing phase acceptance criteria, not new top-level phases.

| Existing phase | Additional research acceptance focus |
|---|---|
| 7–11 — Tracking, evaluation, identity and trajectories | Maintain the original tracking plan; support behaviour evidence continuity and capture tracking-related observation error without requiring persistent person identity. |
| 12–13 — Behaviour annotation | Add a versioned MOHAWk-compatible profile, independent behavioural dimensions, protocol observation units and expert coding. |
| 14–15 — Recognition and human-in-the-loop learning | Compare suitable video foundation models and context-aware interaction approaches; assess uncertainty, abstention and researcher review. |
| 16 — Dataset management | Retain expert reference provenance, independent held-out sites, observation context and study assignment. |
| 17 — Spatial and temporal analysis | Add protocol-level counts/rates, context-stratified analysis and matched-site before/after study summaries. |
| 18–20 — GUI, persistence and export | Expose profile and review controls; persist and export observation protocols, context, study metadata, counts and provenance. |
| 21–22 — Quality assurance and documentation | Verify aggregate calculations, missingness handling, reference isolation, contextual performance reports and data-minimisation controls; document limitations and reproducible use. |
| 23 — Research validation and publication | Map studies to system development, independent expert validation and an environmental-intervention evaluation; prioritise observable behaviour and report evidence rather than assumed scientific validity. |

No completed engineering phase needs to be redesigned merely to adopt this research focus. Proceed with Phase 7.5 — BoT-SORT Integration under the existing plan. Review any necessary schema extensions when the corresponding research requirements are implemented; do not create speculative migrations or prescribe an unverified MOHAWk codebook now.

---

## 32. Engineering Milestone Updates (continued)

### Phase 7.5 — BoT-SORT Integration (2026-12-21)

- User-reported Windows regression at Phase 7.4: 917 passed in 30.68 s.
- Implemented actual Ultralytics BOTSORT through the existing TrackerInterface and TrackingService, with its XYWH motion model and selectable sparse optical-flow GMC or fixed-camera mode without GMC.
- Added immutable BoTSortConfig and explicit create_tracker selection for ByteTrack and BoT-SORT. Shared previously verified Ultralytics backend compatibility, exact candidate index mapping and session-local ID handling without changing the existing public ByteTrack API.
- Enforced matching source image for GMC, validated uint8 image format, privately normalised supported channel layouts and preserved caller-owned pixels. Actual empty frames advance tracking and motion history; reset clears both.
- Appearance Re-ID remains intentionally disabled until Phase 9, consistent with Section 31's task-scoped identity and data-minimisation requirements. Only confirmed detection-associated results are emitted; explicit lifecycle outputs remain Phase 7.6.
- Added 97 non-weight tests and one opt-in actual YOLO plus BoT-SORT test, including real synthetic camera-motion estimation. New suites: 98 passed; complete review regression: **1015 passed in 41.64 s**. Combined tracker suites also tested on Ultralytics 8.3.0 and 8.3.200.
- No dependency, model asset, schema or migration changes. Actual natural-video performance, scientific tracking/behaviour validation and GUI selection remain later work.
- See [BoT-SORT integration](docs/BOTSORT.md).
- Next: **7.6 — Track Lifecycle and Empty-Frame Handling**.


### Phase 7.6 — Track Lifecycle and Empty-Frame Handling

- User-confirmed Phase 7.5 Windows regression: 1015 passed in 60.04 s.
- Added optional lifecycle reporting for ByteTrack and BoT-SORT:
  tentative, tracked, lost, removed and reactivation transitions.
- Preserved default confirmed-only behaviour for backward compatibility.
- Retained original detection associations and timestamps.
- Lost and removed observations carry no fabricated current evidence.
- Missing detections do not prove physical occlusion or absence.
- Added session-scoped transition history through TrackingResult,
  reset isolation and empty-frame lifecycle tests.
- No dependency changes, new model assets or database migration.
- Regression verification is required before accepting this milestone.
- See [Track Lifecycle](docs/TRACK_LIFECYCLE.md).
- Next: **7.7 — Tracking Persistence and Integration Tests**.


### Phase 7.7 — Tracking Persistence and Integration Tests (2026-12-21)

- Phase 7.6 Windows acceptance: 57 lifecycle tests and **1072 total tests passed in 44.56 s**; both implementation and README commits pushed successfully. This confirms the prior pending verification note.
- Implemented independent raw tracking runs, frames, proposals and observations with source detection run provenance, session-local IDs, actual backend version/configuration, frame step and lifecycle history. Existing research Track and Subject records are not automatically created or linked.
- Added migration 77c0a1e00001 after 30b6c3d00101: four normalized tracking tables, indexes, composite evidence foreign keys and an additional unique detection-frame key. No existing data is dropped or rewritten by upgrade.
- Added transactional repository and persistence service for bounded batches, run lifecycle, rollback, scoped statistics, immutable result reconstruction and paginated transition history. Replay completed detection runs with real ByteTrack or BoT-SORT (including optional matching GMC frames) without re-running detection.
- Distinguish processed empty frames, unobserved tracks and unprocessed frames. Require explicit lifecycle reporting, preserve exact original detector evidence and reject out-of-order frames, invalid transitions, cross-session records and reuse of removed IDs.
- Added **75 PostgreSQL integration/validation tests**. Full review regression: **1147 passed, 1 warning in 29.48 s**, including actual YOLO checkpoint opt-in. Upgrade, downgrade and re-upgrade in a disposable database preserved prior detection evidence; Alembic check reported no new upgrade operations.
- No new dependencies or model assets. Apply the migration before running the new tests. Scientific tracking performance, GUI approval and promotion to research subjects/tracks remain later work.
- See [Tracking Persistence](docs/TRACKING_PERSISTENCE.md) and [verification record](docs/verification/PHASE_7_7.md).
- Next: **Phase 8 — Tracking Evaluation and Optimisation**.


### Phase 8.1 — Reference Tracking Datasets (2026-12-21)

- Phase 7.7 Windows acceptance: 75 persistence tests passed in 48.91 s and 1147 total tests passed in 89.19 s after applying Alembic revision 77c0a1e00001. The initial missing-table failure was resolved by upgrading the configured PostgreSQL database to head.
- Added immutable versioned tracking reference frames, boxes and sequence-local reference IDs; constant class taxonomy, dimensions, explicit approved/exhaustive regularly sampled frame coverage and normalized content SHA-256.
- Added dataset manifests with development/validation/test roles, consistent taxonomy and exact source/video overlap checks across split roles. Synthetic examples are restricted to development; broader site/subject/related-clip leakage checks remain later work.
- Added a strict reviewed pedestrian-only MOTChallenge 9-column GT subset converter: original one-based to zero-based frame and XYXY geometry mapping, preserved visibility fraction and input file hashes. Unsupported ignore/distractor rows and out-of-image geometry fail closed. This is not official MOTChallenge preprocessing and no external benchmark data is included.
- Added read-only completed tracking-run/reference alignment against captured source video ID/hash, frame step, original frame dimensions, class mapping and complete reference coverage. Raw tracker observations and local IDs remain separate from reference identities.
- Added CLI for offline dataset validation, split overlap checking, curated MOT import and persisted run alignment. No IDF1/HOTA scores are computed in this phase.
- Added **118 tests**, including native JSON validation, MOT parsing and real ByteTrack reference-alignment PostgreSQL integration. Full review regression: **1265 passed, 1 warning in 132.11 s**, including actual YOLO opt-in; Alembic check reported no new upgrade operations.
- No new dependencies, database changes or model assets. See [Tracking Reference Datasets](docs/TRACKING_REFERENCE_DATASETS.md), [synthetic example](docs/examples/tracking_reference_dataset.example.json) and [verification record](docs/verification/PHASE_8_1.md).
- Next: **8.2 — IDF1 and HOTA Evaluation**.


### Phase 8.2 — IDF1 and HOTA Evaluation (2026-12-21)

- Phase 8.1 Windows acceptance: 118 focused tests passed in 71.59 s and **1265 full tests passed in 125.51 s**; synthetic reference validation CLI returned the expected dataset hash and counts.
- Added a tracker-independent, versioned IoU evaluation protocol with global identity matching (IDTP, IDFP, IDFN, IDP, IDR, IDF1) and 19-threshold HOTA, DetA, AssA, DetRe, DetPr, AssRe, AssPr, LocA and OWTA. Per-class metrics and class-isolated detection-weighted pooling retain counts and per-threshold results.
- Default evaluation includes confirmed detection-associated boxes only. Tentative and predicted boxes are explicit opt-in choices; all exclusions are counted. Unobserved and removed observations never provide fabricated geometry. The evaluator preserves separate reference, tracker and research subject IDs.
- Added provenance-checked, read-only evaluation of a completed persisted tracking run with dataset/reference hashes, run configuration, source detector details and coverage. JSON evaluation CLI supports synthetic demonstration and real aligned runs.
- Independently compared the implementation against TrackEval 1.3.0 on **300 synthetic scenes / 70,200 scalar comparisons** (maximum absolute difference 2.22e-16, tolerance 1e-12).
- Added **83 tests**; complete review regression: **1348 passed, 1 external pytest-plugin warning in 13.83 s**. Alembic check clean.
- Added SciPy as an explicit direct dependency in the single requirements.txt; no new model assets, schema or migration. The demonstration is mathematical verification, not real-world tracking/behaviour performance or official MOTChallenge benchmarking. Long-interval resource limits and dataset-wide aggregation remain later work.
- See [Tracking Evaluation](docs/TRACKING_EVALUATION.md) and [verification record](docs/verification/PHASE_8_2.md).
- Next: **8.3 — ID Switch and Fragmentation Analysis**.


### Phase 8.3 — ID Switch and Fragmentation Analysis (2026-12-21)

- Phase 8.2 Windows acceptance: 83 focused tests passed in 43.91 s and **1348 full tests passed in 114.78 s**.
- Added a versioned CLEAR-style continuity analysis protocol using strict shared evaluation alignment and eligibility, class-isolated temporal matching, valid previous-sample match priority, and separate last-known identity history.
- Added frame-level matches/IoUs, missed reference and unmatched tracker IDs, ID switch events, recovered fragmentations and separate absence-only recoveries with original frames, timestamps and sample counts. No absence/miss is treated as proof of physical occlusion.
- Added per-reference coverage, matched tracker IDs, leading/trailing and longest consecutive misses, MT/PT/ML/never-tracked counts, class and pooled statistics with precision/recall, mean matched IoU and MOTA-style ratio. Leading/trailing misses do not inflate fragmentation. Exact protocol choices and empty-denominator semantics are documented.
- Added a read-only provenance-aware continuity service and JSON CLI, synthetic fixture, independent verification script and documentation. No automatic correction, research identity assignment or modification to stored source evidence.
- Added **84 tests**; full review regression: **1432 passed, 1 external pytest-plugin warning in 15.97 s**. Alembic check clean.
- Restricted independent TrackEval CLEAR 1.3.0 verification: 300 synthetic scenes, 1,800 scalar comparisons, maximum difference 2.22e-16. UBAAS explicitly distinguishes reference absence from missed reference evidence; this is not full TrackEval/MOTChallenge equivalence. Prior IDF1/HOTA verification also re-passed and its demo is byte-identical.
- No new dependencies, migration, weights or external datasets. Real-world empirical performance, occlusion analysis and large-scale performance remain later work.
- See [Tracking Continuity](docs/TRACKING_CONTINUITY.md) and [verification record](docs/verification/PHASE_8_3.md).
- Next: **8.4 — Occlusion and Lost-Track Scenarios**.


### Phase 8.4 — Visibility and Lost-Track Diagnostics

- Phase 8.3 Windows acceptance: 1432 tests passed.
- Added reference visibility strata, contiguous occlusion and missed-reference episodes, immediate recovery and identity preservation diagnostics, read-only service and CLI.
- Added 11 passing focused synthetic tests; full regression pending. No dependency or schema changes.
- See [Tracking Occlusion](docs/TRACKING_OCCLUSION.md) and [verification](docs/verification/PHASE_8_4.md).


## Phase 8.4 Part 2 — Recovery window and conditional identity diagnostics

Adds configurable delayed recovery, censoring, timestamp-based mean recovery delay and conditional visibility identity scores (not official IDF1). See docs/TRACKING_OCCLUSION.md. Baseline: 1443 tests confirmed on Windows. Local targeted regression: 168 passed. Two PostgreSQL integration tests added but not executed locally; full-suite verification pending.

Phase 8.5 (initial): bounded grid search over saved detections, fixed-camera ByteTrack and BoT-SORT (GMC disabled), sequence-macro HOTA then IDF1 ranking. Development/validation only; test split rejected. No real-data winner established. Database replay integration and full regression remain to be verified. No new dependency or migration.


## Phase 8.5 Part 2 — Verified Tracker Comparison and Parameter Optimisation (2026-12-21)

- Phase 8.5 initial Windows acceptance: 8 focused tests passed in 15.40 s; **1461 full tests passed in 96.96 s**.
- Added completed-source/hash/frame/taxonomy preflight and per-candidate detection digest verification; identical saved results replayed through independent ByteTrack and BoT-SORT configurations.
- Added optional BoT-SORT sparseOptFlow GMC using verified original video pixels and nominal-FPS frame alignment; fixed-camera mode remains the default. No appearance Re-ID or automatic identity decisions.
- Added schema-2 experiment reports, reproducible parameter grids, macro HOTA/IDF1 ranking, continuity/ID switch/fragmentation diagnostics, visibility strata and delayed recovery statistics. Optional held-out test manifests check exact source overlap without tuning on test data.
- Added **20 tests**; PostgreSQL/actual-tracker focused review: **28 passed in 5.10 s**, complete local review: **1481 passed in 20.01 s** (one external pytest-plugin deprecation warning in each). Alembic check clean.
- No new dependencies, migration, models or datasets. Controlled fixtures verify software correctness, not empirical tracker superiority; independent reviewed test data, site/person/split separation and Windows acceptance remain necessary. GMC is limited to matching nominal-FPS original video evidence.
- See [Tracker Comparison](docs/TRACKER_COMPARISON.md), [example plan](docs/examples/tracker_comparison_plan.example.json) and [verification](docs/verification/PHASE_8_5.md).
- Next: **8.6 — Performance Regression Tests**.


## Phase 8.6 — Performance Regression Tests (initial implementation)

End-to-end comparison benchmarking, explicit machine baseline, configurable regression thresholds and per-candidate quality checks. See `docs/TRACKING_PERFORMANCE.md`. Frame latency, native/GPU memory and full integration verification remain pending.


## Phase 8.6 Part 2 — Profiled Performance Regression and Long-sequence Optimisation (2026-12-21)

- Phase 8.6 initial Windows acceptance supplied by researcher: 20 focused tests passed in 63.13 s and **1501 full tests passed in 108.31 s**.
- Added opt-in per-update timing at the tracking persistence boundary, schema-2 profiler reports by candidate/reference/repetition, tracker-only effective FPS, mean/median/P95/P99/max and early/late latency. DB/image decoding and callback time are excluded from frame latency; full experiment duration remains separate.
- Added sampled process RSS and optional per-device PyTorch CUDA allocator peaks, environment/thread fingerprints and matching-profile regression checks. CPU-only/no CUDA is explicitly unavailable, not zero. Peak RSS is sampled, not an exact OS lifetime peak; CUDA allocator metrics are not total VRAM. Schema-1 benchmark remains available via --legacy.
- Added exact positive-edge component identity assignment and a sparse global HOTA alignment path, preserving the full sequence and original metric protocol. Dense path remains for small problems; per-frame, component and sparse-pair resource guards remain. Conditional visibility identity statistics use the same exact component assignment.
- Added **30 tests**; full isolated PostgreSQL/actual-tracker review: **1531 passed in 22.20 s**, focused performance review: **50 passed in 5.30 s** (one external pytest-plugin deprecation warning each). Alembic check clean. The 3,200-identity synthetic long sequence (10.24M hypothetical global cells) completes with perfect expected IDF1/HOTA; dense/sparse parity and component-vs-dense assignment tests pass.
- Added psutil to the single requirements.txt as a direct dependency. No schema/migration or model assets added. Actual CUDA hardware, independent urban benchmark performance and very dense/large sequence limits are not established by these fixtures. See [Tracking Performance](docs/TRACKING_PERFORMANCE.md) and [verification](docs/verification/PHASE_8_6.md).
- Phase 8 software acceptance awaits the researcher's Windows regression. Next: **9.1 — Re-ID Interface**; identity proposals remain researcher-reviewed, never automatically approved.


## Phase 9.1 — Person Re-Identification Interface (2026-12-21)

- Researcher Windows acceptance of Phase 8.6: 50 focused and 1531 full tests passed.
- Added `src/reid` model-independent appearance extraction contract, observation provenance, BGR crop validation, immutable L2-normalized embeddings and same-model cosine similarity.
- No automatic identity linking, model weights, database writes, or new dependencies. Model fingerprint is supplied by the adapter; actual weight verification is deferred.
- 31 focused mock-backed tests passed locally; full-suite and real-model validation remain pending. See `docs/REID_INTERFACE.md`.


## Phase 9.2 — OSNet Integration (initial)

- Researcher confirmed 1562 tests at Phase 9.1. Added a trusted TorchScript OSNet embedding adapter with SHA-256 verification, explicit CPU/CUDA selection, RGB preprocessing and validated output.
- 41 focused tests passed (10 new); synthetic model only. Actual pretrained OSNet, CUDA hardware and full-suite validation remain outstanding. No dependencies or schema changes. See `docs/REID_OSNET.md` and `docs/verification/PHASE_9_2.md`.


## Phase 9.2 — ExportedProgram revision

- Supersedes the initial TorchScript adapter above with `torch.export.export`, `torch.export.save`, `torch.export.load` and `ExportedProgram.module()` using `.pt2` artifacts.
- Fixed input contract, trusted digest verification and explicit device selection retained; export for the target device. No automatic identity links.
- Local CPU PyTorch 2.10.0: 44 focused tests passed, one deserialization warning. Real OSNet, CUDA, PyTorch 2.16 and full suite remain unverified. Expected full total: 1575. See `docs/REID_OSNET.md`.


## Phase 9.2 Part 2 — Pretrained OSNet export and validation

- Researcher confirmed the revised adapter on Windows with PyTorch 2.16.0+cpu: 44 focused and 1575 total tests passed.
- Added the attributed native OSNet x1.0 architecture, SHA-256-gated checkpoint loading, strict feature-tensor validation, a local checkpoint-to-PT2 export CLI and a reproducible parity manifest. Only the optional training classifier is excluded. All 565 feature tensors loaded from the upstream MSMT17 checkpoint.
- Export validation checks eager and reloaded outputs on three controlled probes and the production 512-dimensional normalized embedding contract. No model weights are bundled; no automatic downloads or identity linking, database migrations or new dependencies.
- See `docs/REID_OSNET.md`, `docs/verification/PHASE_9_2.md` and `docs/verification/phase_9_2_osnet_export.json`. Recognition accuracy and CUDA remain to be evaluated. Next: Phase 9.3 — Appearance Feature Extraction.
- PyTorch 2.16 rejects the older official checkpoint container in safe-loading mode. A separate one-time tensor-only repack produces the modern ZIP-format checkpoint without changing the main environment. The original source hash is preserved in provenance.
- Final local Linux CPU verification using PyTorch 2.16.0+cpu and torchvision 0.29.2+cpu: 64 focused and 1595 full-suite tests passed (20 additional tests); one unrelated AnyIO deprecation warning. All 567 tensors survived repacking exactly, and all three export parity probes had zero maximum absolute error. Alembic check clean. Windows verification of this part remains pending.


## Phase 9.3 — Frame Appearance Feature Extraction

Added frame-local detection-associated appearance extraction with original detector crops, configurable quality filters, skip diagnostics and provenance validation. No automatic identity assignment. See `docs/REID_APPEARANCE_EXTRACTION.md` and `docs/verification/PHASE_9_3.md`.


## Phase 9.4 — Track Appearance Gallery

Added bounded in-memory appearance galleries scoped by video, tracking session and tracker ID, with single-model validation, atomic batch insertion, duplicate handling and explicit removal. Defaults: 20 samples per track, 10000 tracks. No identity assignment or persistence. See `docs/REID_APPEARANCE_GALLERY.md` and `docs/verification/PHASE_9_4.md`.


## Phase 9.5 — Similarity Matching

- Read-only pairwise cosine comparison of retained appearance samples within one video and tracker session. Distinct track keys required; missing evidence rejected.
- Mean (default), maximum and top-k mean aggregation; k is capped at available pair count. Scores range from -1 to 1 and are not calibrated identity probabilities. No automatic linking, candidate ranking or subject mutation.
- Gallery model compatibility is inherited from the single-model gallery. Pairwise matrix uses O(n*m) memory; default gallery capacity is 20 samples per track. No new dependencies or migration.
- Verification: 17 new tests; matching plus gallery: 36 passed; all Re-ID: 119 passed, 1 skipped (optional real checkpoint), 1 PyTorch warning. Full Windows suite pending; expected 1651 passes with previous optional test enabled. No real-world accuracy claim.


## Phase 9.6 — Local trajectory continuity proposals (Part 1)

Adds immutable endpoint evidence and pending-only proposals for distinct tracks within one video and tracking session. Requires strictly increasing frame and time, caller-supplied positive time and pixel-distance limits, and actual first/last observations in a shared fixed-camera coordinate system. No appearance matching, identity assignment, automatic merging, persistence or review workflow. Thresholds require local calibration. This is a pairwise primitive, not a batch candidate generator.

Verification: 14 dedicated synthetic tests passed in the Linux environment. Full Windows regression remains pending. No dependency or schema changes.


## Phase 9.6 Part 2 — Batch local continuity candidate generation

- User-confirmed Part 1 on Windows: 1665 total, 50 shared and 14 dedicated tests passed.
- Added immutable first/last detector-associated track spans and collection from chronological TrackingResult objects, explicit candidate policy, scoped temporal-window generation, duplicate/conflict controls, deterministic IDs and review ranking by time gap then pixel distance. The batch records checked/rejected/eligible/omitted counts; input/pair budgets fail closed and the output cap reports truncation.
- All proposals remain pending, in-memory, within a single fixed-camera video/session slice. No appearance comparison, automatic identity linking, persistence, GUI or subject mutations. Thresholds must be calibrated; ranks are review order, not identity probabilities.
- Verification on Linux CPU PyTorch 2.16.0+cpu: 37 new tests passed, 87 shared tests passed, 170 Re-ID tests passed and one skipped, full suite 1701 passed and one optional pretrained OSNet test skipped. One unrelated AnyIO deprecation warning. Alembic check clean. Expected user full total with previous optional tests enabled: 1702.
- No new dependencies, schema changes or model changes. See `docs/REID_CANDIDATES.md`, `docs/verification/PHASE_9_6.md` and `docs/verification/phase_9_6_batch_candidates.json`. Next: 9.7 — Human-in-the-Loop Re-ID Review.


## Phase 9.7 — Human-in-the-Loop Re-ID Review

- User confirmed Phase 9.6 Part 2 on Windows: 1702 total, 87 combined and 37 dedicated tests passed.
- Added a bounded single-worker candidate review queue with explicit approve, reject, uncertain, defer and reopen actions, validated immutable candidate evidence, status filtering and summaries. Each decision requires a reviewer ID, reason, UTC timestamp and expected revision; corrections require a separately logged reopening. Incompatible simultaneous approvals of alternative successors/predecessors are rejected without automatically resolving other proposals.
- Immutable append-only in-memory audit events preserve the candidate ID, reviewer, timestamp, action, previous/new status, sequence, revision and reason. Approval refers to a local continuity proposal only, never identity assignment or a track/subject merge. No automatic appearance matching, authentication, database changes or GUI. Durable review storage and multi-worker transactions remain future work.
- Linux CPU PyTorch 2.16.0+cpu verification: 51 new tests passed, 102 shared tests passed, 221 Re-ID tests passed with one optional pretrained OSNet test skipped, full suite 1752 passed with that one skip. One unrelated AnyIO deprecation warning; Alembic check clean. Expected Windows full count with the previous optional tests enabled: 1753.
- All previous requirements and model artifacts are unchanged. See `docs/REID_REVIEW.md`, `docs/verification/PHASE_9_7.md` and `docs/verification/phase_9_7_review_example.json`. Next: Phase 9.8 — Re-ID Persistence.


## Phase 9.8 — Re-ID Persistence (local continuity review)

- User confirmed Phase 9.7 on Windows: 1753 total, 102 combined and 51 dedicated tests passed.
- Added normalized PostgreSQL review batch, candidate and event tables. Additive Alembic revision 98c0a1e00001 follows 77c0a1e00001; no existing table changes. A completed tracking/detection run and explicit complete fixed-camera frame slice are required. Candidate evidence is generated from stored detection-associated person track boxes using Phase 9.6.
- Introduced transactional ReIDPersistenceService for idempotent batch creation, listing, immutable snapshot recovery and explicit reviewer decisions. Batch/source row locks serialize service writes, scoped foreign keys and unique/check constraints preserve relational integrity, and replay through Phase 9.7 validates revision/status history and competing approvals. Candidate fingerprint checks retained evidence and deduplication; no automatic linking or subject/track mutations.
- Review history is durable and append-only via the service. Source deletion cascades according to existing project lifecycle. Privileged SQL changes are not cryptographically tamper-evident; reviewer authentication, cross-batch reconciliation, appearance embedding storage and GUI remain separate future work.
- Local Linux CPU PyTorch 2.16.0+cpu: 43 new tests passed; 145 related tests passed; full suite 1795 passed, 1 optional pretrained OSNet test skipped, 1 unrelated AnyIO warning. Expected Windows total with previous optional tests enabled: 1796. Upgrade/downgrade/re-upgrade, prior synthetic project/video preservation and Alembic check verified on isolated PostgreSQL.
- No requirements or model changes. See `docs/REID_PERSISTENCE.md`, `docs/verification/PHASE_9_8.md` and `docs/verification/phase_9_8_persistence_report.json`. Next: Phase 9.9 — Re-ID Evaluation.


## Phase 9.9.1 — Evaluation Architecture

Added immutable scoped reference pairs and read-only confusion counts for retained local continuity proposals. Uncertain and unlabelled predictions remain separate. Eight dedicated tests passed locally; full regression pending. No dependency or migration changes. See docs/REID_EVALUATION.md and docs/verification/PHASE_9_9_1.md.


## Phase 9.9.2 — Reference Dataset and Ground Truth

Phase 9.9.2 adds strict schema-version-1 JSON loading for local track continuity references. Each file has a reference ID, video ID, tracking session ID, annotation source, version and ordered labelled pairs. Labels are positive, negative or uncertain; unlabelled pairs are omitted. Duplicate JSON keys, duplicate directed pairs, invalid IDs and unknown fields are rejected. SHA-256 fingerprints original bytes, not annotation authenticity. Input is limited to 16 MiB. The example is synthetic. Annotation independence and track existence require researcher verification. No database or dependency changes.


## Phase 9.9.3 — Evaluation Metrics

Phase 9.9.3 adds descriptive metrics for retained local continuity proposals: precision, recall, F1, specificity, accuracy, negative predictive value and definite-label prediction coverage. Undefined ratios return None (JSON null); uncertain and unlabelled predictions are excluded from confusion-based metrics. Accuracy and specificity apply only to explicitly labelled pairs. Recall measures the retained queue, not uncapped generation. F1 uses 2TP/(2TP+FP+FN). No identity linking, dependency or database changes. Ranking, threshold analysis and real-data validation remain future work. 39 dedicated tests and 167 related tests passed locally; full regression pending. Expected Windows total: 1861.


## Phase 9.9.4 — Candidate Ranking Evaluation (2026-12-22)

- Researcher confirmed Phase 9.9.3 on Windows: 39 dedicated, 65 evaluation-related, 167 combined and 1861 full-suite tests passed.
- Added read-only, versioned Top-K evaluation of the original retained global local-continuity review queue. Configurable cutoffs, judged precision, recall of known positive pairs, definite-label coverage, precision lower/upper bounds, first known positive rank, and explicit retained/eligible/omitted counts. Unknowns occupy their original ranks, and zero-denominator ratios return None (JSON null).
- Prefix size is min(k, retained_count); no padding or inferred negatives. Empty batches require caller-supplied original source scope. Scope, evidence, canonical IDs, ordering and counts are validated using the existing candidate review validator. No identity assignment, automatic merges, model or schema changes. No real-data performance claim or per-query identity retrieval mAP/CMC.
- Local Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 51 dedicated, 116 evaluation-related and 218 combined tests passed; full regression 1911 passed and 1 optional pretrained OSNet test skipped (one unrelated AnyIO deprecation warning). Alembic check clean on isolated PostgreSQL. Expected researcher Windows total with the previous optional test enabled: 1912. See docs/REID_RANKING_EVALUATION.md, docs/verification/PHASE_9_9_4.md and the synthetic ranking example JSON.
- Requirements and migrations unchanged. Next planned subphase: 9.9.5 — Threshold and Policy Evaluation.


## Phase 9.9.5 — Threshold and Policy Evaluation (2026-12-22)

- Researcher confirmed Phase 9.9.4 on Windows: 51 dedicated, 116 evaluation-related, 218 combined and 1912 full-suite tests passed.
- Added a bounded, deterministic, read-only Cartesian grid of local temporal-gap (seconds) and endpoint-distance (pixels) gates. Each policy regenerates the queue on identical fixed spans and common input/pair/output budgets. Per-video counts, metrics and original-rank summaries; pooled confusion metrics; defined-case macro precision, recall, F1 and coverage; conservative precision bounds and workload (eligible, retained, omitted and scan counts). No implied negatives from unknown labels.
- Only declared development/validation cases, one source session per video and one split per report. All referenced tracks must occur in the supplied spans. Report includes reference version/source/SHA-256, independent source scope, ordered-span fingerprint, explicit policies and global budget. Budget failures return no partial report. The caller must establish label independence, split integrity and source completeness; metadata cannot authenticate those assertions.
- Optional researcher-specified minimum pooled recall, precision lower bound and label coverage select the feasible trial with minimum retained workload (deterministic ties); undefined metrics never qualify. No automatic application or identity linking, no universal thresholds, no real-data accuracy claim, no OSNet similarity calibration.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 80 dedicated, 196 evaluation-related and 298 combined tests passed. Entire suite: 1991 passed, 1 optional real pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (257.15 seconds). Alembic upgrade and check successful on isolated PostgreSQL. Expected Windows total with the previously enabled optional test: 1992, pending researcher confirmation. See docs/REID_POLICY_EVALUATION.md, docs/verification/PHASE_9_9_5.md and the generated synthetic policy example JSON.
- Requirements, existing model artifacts and migrations unchanged. Next planned subphase: 9.9.6 — Error Analysis and Failure Cases.


## Phase 9.9.6 — Error Analysis and Failure Cases (2026-12-22)

- Researcher confirmed Phase 9.9.5 on Windows: 80 dedicated, 196 evaluation-related, 298 combined and 1992 full-suite tests passed.
- Added read-only, bounded diagnosis of the union of retained local continuity proposals and explicit directed reference pairs, with all known/unknown outcomes, original retained IDs/ranks, source endpoint presence and measurements, and retained alternative-successor/predecessor counts. No inferred negative pairs or causal identity claims.
- The original source span tuple, independently supplied video/session scope and policy must reproduce the validated candidate batch exactly before attribution. False negatives have one primary operational reason: missing both/previous/following spans, non-positive time gap, gap threshold, non-increasing frame, distance threshold, or output cap. Numeric distance overflow is explicit and JSON-safe; unknown labels do not count as errors. Missing spans are reported, not assumed to be detection failures.
- Immutable diagnostics and reason counts are bounded by a 100,000-row limit; budget or replay failures return no partial report. Scope, original policy, queue counters, ordered-span SHA-256 and semantic reference digest support reproducibility, not source authentication. No changes to tracks, identity decisions, models, database or migrations.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 56 dedicated, 252 evaluation-related and 354 combined tests passed; whole suite 2047 passed, 1 optional real pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (43.62 seconds). Alembic upgrade/check successful on isolated PostgreSQL. Expected Windows total with the previously enabled optional test: 2048. See docs/REID_ERROR_ANALYSIS.md, docs/verification/PHASE_9_9_6.md and generated synthetic example covering every miss category.
- Requirements and all previous model artifacts unchanged. Next planned subphase: 9.9.7 — Evaluation Reporting and Export.


## Phase 9.9.7 — Evaluation Reporting and Export (2026-12-22)

- Researcher verified Phase 9.9.6 on Windows: 56 dedicated, 252 evaluation-related and 354 combined tests passed; full suite 2040 passed, 8 skipped, 0 failed (2048 collected). The reasons for the eight Windows skips were not supplied; use pytest -q -rs to display them.
- Added immutable, versioned single-case research reports combining consistent replay/error, confusion metrics, original-rank prefixes and optional same-source development/validation policy comparisons. Explicit experiment ID, split, source scope, reference version/source/file SHA-256 and semantic fingerprints retained. Fixed-policy test reporting is supported; grid comparison on declared test data is rejected. Standalone multi-video policy reports can also be exported.
- Deterministic JSON and CSV tables for summaries, ranking, missed-positive reasons, per-policy sources/trials/cases/rankings, and optional per-pair diagnostics. Summary exports omit pair details from both JSON and CSV by default. No raw media or appearance embeddings exported. CSV text formula-trigger mitigation and null/blank ratio handling are explicit.
- No-overwrite new-directory export with serialized byte budget and last-written versioned manifest of filenames, sizes and SHA-256; strict bounded integrity verification rejects unexpected files, invalid paths, symlink entries and corruption. Hashes are not signatures or evidence authentication. No database or identity mutations.
- Added source-span schema 1 loader and scripts.export_reid_evaluation export/verify CLI with independently declared source scope. Generated and verified the synthetic example bundle; no real-data accuracy claim or calibrated threshold. See docs/REID_EVALUATION_REPORTING.md and docs/verification/PHASE_9_9_7.md.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 76 dedicated, 328 evaluation-related and 430 combined tests passed; full suite 2123 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (44.85 seconds). Alembic upgrade/check successful on isolated PostgreSQL. Expected total Windows collection: 2124 (2048 + 76), or 2116 passed and 8 skipped if the earlier skip conditions remain unchanged.
- Requirements, existing model artifacts and migrations unchanged. Next planned subphase: 9.9.8 — Re-ID Evaluation Service and Integration.


## Phase 9.9.8 — Re-ID Evaluation Service and Integration (2026-12-22)

- Researcher confirmed Phase 9.9.7 on Windows: 76 dedicated, 328 evaluation-related and 430 combined tests passed; full suite 2116 passed, 8 skipped, 0 failed (2124 collected). The eight skips were explicitly identified: seven opt-in YOLO checkpoint tests (UBAAS_YOLO_WEIGHTS), one trusted pretrained OSNet export test (UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256). Nine-payload sample export verified.
- Added a read-only database evaluation service for persisted local continuity review batches. It validates stored evidence and audit history, re-collects all observed person track spans across the original complete frame slice including empty frames, and requires exact candidate replay under the original policy before computing existing evaluation metrics, ranking, miss diagnostics and optional development/validation comparisons. Test split comparisons are prohibited; independent versioned reference required. Review decisions do not become ground truth, and evaluation writes no database records or identity assignments.
- Added optional database-local source provenance (project/video/session, batch, tracking and detection run IDs, frame range/step and existing batch fingerprint) to immutable research reports and JSON/CSV exports. Standalone reports retain previous export bytes/schema. Original candidate and reference fingerprints and evaluated spans digest support reproducibility but do not authenticate source data. Phase 9.8 did not hash every original span; replay cannot detect edits leaving the stored queue and counters unchanged. Caller remains responsible for slice alignment and reference independence.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 43 dedicated and 516 combined tests passed; full suite 2166 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (42.34 seconds). Alembic upgrade/check successful on isolated PostgreSQL; previous example export verified. Expected Windows collection 2167, or 2159 passed and 8 skipped with the same optional-test configuration.
- No new requirements, migrations, model weights or real-data Re-ID performance claims. See docs/REID_EVALUATION_SERVICE.md and docs/verification/PHASE_9_9_8.md. Next planned subphase: 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification.


## Phase 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification (2026-12-22)

- Researcher confirmed Phase 9.9.8 on Windows: 43 dedicated and 516 combined tests passed; full suite 2159 passed, 8 skipped, 0 failed (2167 collected, 195.16 seconds). Seven genuine YOLO opt-in cases required UBAAS_YOLO_WEIGHTS and one trusted pretrained OSNet export case required UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256; none were test failures.
- Added three cross-subphase workflow acceptance tests exercising native synthetic-checkpoint OSNet PT2 conversion/loading, original crop extraction and unit embeddings, bounded gallery and read-only matching, real PostgreSQL continuity source/persistence, independent reference evaluation despite contradictory researcher decisions, capped held-out reporting, repeated JSON/CSV exports and manifest integrity. Existing researcher Track/Subject links and observation state are preserved. Appearance scores remain separate from temporal/geometric continuity candidates; no automatic identity assignment or appearance/geometry fusion.
- Added scripts.verify_reid_acceptance to audit bounded local pytest JUnit evidence, check counters and required workflow/checkpoint cases, recognize the eight explicitly allowed optional skip reasons, reject missing/failed/errored cases and unexpected skips, and distinguish software acceptance from optional real checkpoint verification and research validation. Default software gate permits only known checkpoint skips; --require-checkpoints requires all eight genuine checkpoint cases to pass. The digest identifies submitted evidence, not its authenticity or proof of complete collection.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 24 dedicated checks, 659 Re-ID tests passed and 1 optional OSNet skip; full suite 2190 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (50.01 seconds). Real YOLO opt-in 7 cases passed locally; software acceptance passed, checkpoint verification pending, research validation not assessed. Alembic upgrade/check successful on isolated PostgreSQL. Expected Windows collection 2191, or 2183 passed and 8 skipped with previous optional checkpoint configuration.
- No new requirements, migrations, model weights or production algorithms. See docs/REID_PHASE_ACCEPTANCE.md, docs/verification/PHASE_9_9_9.md and the local JUnit audit JSON. Engineering acceptance is separate from real pretrained-checkpoint verification and real-video scientific validation; do not claim either as complete if pending. Next planned stage after researcher confirmation: Phase 10.1 — Subject Lifecycle, within Subject and Track Management.


## Phase 10.1 — Subject Lifecycle (2026-12-22)

- Researcher confirmed Phase 9.9.9 on Windows: 24 dedicated tests, 659 Re-ID tests passed with one optional skip; full suite 2183 passed, 8 skipped, 0 failed (2191 collected, 205.80 seconds). JUnit software_acceptance passed, missing required tests and unexpected skips empty; genuine checkpoint verification pending and research_validation not_assessed. Alembic check successful. Scientific Re-ID validation remains outstanding.
- Added project-scoped SubjectService with immutable snapshots, explicit pseudonymous subject creation, lookup, deterministic bounded active/archived/all pagination, metadata updates, archive with reason/time and restoration. Numeric Subject ID is independent of tracker IDs, and current subject codes are unique within a project including archived records. New codes are trimmed, ASCII pseudonyms and case-sensitive; existing legacy values retained. Renaming frees the old code. Revision tokens and row locks reject stale concurrent writes; no-op updates preserve timestamps/version, database uniqueness ensures concurrent duplicate rejection and rollback.
- Additive migration 1010a1e00001 extends the existing subjects table with is_active, revision, archived_at and archive_reason. Database constraints enforce positive revisions and archive-state consistency. Existing rows become active revision 1 without rewriting their existing research IDs, codes, notes or relationships. Archived subjects retain Track/behavioural-event evidence; new archive-target links and annotations including implicit subject via Track are rejected through supported legacy paths. Referenced subject hard deletion is blocked through the repository; unreferenced legacy deletion and project/database administration retain existing behavior. The user-facing service has no hard-delete or automatic assignment operation.
- Revision is a concurrency token, not full change history or undo/redo. Restoring clears current archive reason/time; user authorization and global data-retention policies are separate. Full track assignment rules remain Phase 10.3; audit history/undo remain Phase 10.7. No automatic identity resolution, real person recognition, or new model dependencies.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 72 dedicated and 88 combined tests passed; full suite 2262 passed, 1 existing optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (49.96 seconds). Legacy record/track migration preservation, isolated downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2263, or 2255 passed and 8 skipped with prior optional checkpoint configuration.
- No new requirements or model artifacts. Back up important databases; run python -m alembic upgrade head before tests. See docs/SUBJECT_LIFECYCLE.md and docs/verification/PHASE_10_1.md. Next: Phase 10.2 — Track Lifecycle.


## Phase 10.2 — Track Lifecycle (2026-12-22)

- Researcher confirmed Phase 10.1 on Windows: 72 dedicated tests passed; initial full suite 2255 passed and 8 known optional skips. After configuring existing local YOLO and compatible modern OSNet source checkpoints and OSNet SHA-256, the researcher reran the suite: **2263 passed, 0 skipped, 0 failed (220.25 seconds)**. All previously optional genuine checkpoint cases ran successfully on the researcher's machine; scientific validation on independent research footage remains outstanding.
- Added research TrackService with immutable project/video-scoped snapshots, explicit manual unassigned Track creation, get/list with bounded active/archived/all pagination, code/interval editing, archive with reason/time and restoration. Research Track IDs remain independent of algorithm tracking IDs and researcher Subject IDs. New intervals require known finite video duration and finite 0 <= start <= end <= duration; zero-length intervals supported. New codes use trimmed case-sensitive ASCII identifiers, unique per video including archived rows. Legacy identifiers, source metadata and intervals are not rewritten.
- Additive migration 1020a1e00001 adds track is_active, revision, archived_at and archive_reason plus a behavioural_events.track_id lookup index. Existing rows become active revision 1 while retaining every original ID, range, Subject and event relationship. Database check constraints enforce positive revision and consistent archive state. New interval changes cannot exclude any linked behavioural event, irrespective of approval status; conflicting updates and stale edits roll back. No-op updates preserve revision/time.
- Existing Track/annotation/event paths lock the Track to serialize interval/archive/relationship checks; annotation and legacy Track assignment use Track-before-Subject lock order. Archived Tracks preserve historical linked events and Subject relationships while blocking new/changed event links and new/changed Subject assignments. Legacy assignment advances revision on actual changes; unlinked/unreferenced legacy deletion remains compatible, linked/referenced hard deletion is blocked. No automatic identity assignment, import of tracker proposals, frame geometry editing, trajectory editing or cross-table DB triggers. Direct SQL/admin paths can bypass service rules; revision is not change history. Full researcher assignment/detachment belongs to 10.3; undo/redo to 10.7.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 94 dedicated and 182 combined tests passed; full suite 2356 passed, 1 existing optional pretrained OSNet test skipped (researcher's trusted checkpoint unavailable locally), 1 unrelated AnyIO deprecation warning (49.87 seconds). Legacy migration fixture preservation, isolated downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2357, all passed if previously configured genuine checkpoint tests remain enabled and succeed; otherwise 2349 passed and 8 known skips under prior disabled configuration.
- No new requirements or model weights. Back up important databases; apply python -m alembic upgrade head before testing. See docs/RESEARCH_TRACK_LIFECYCLE.md and docs/verification/PHASE_10_2.md. Next: Phase 10.3 — Track-to-Subject Assignment and Detachment.


## Phase 10.3 — Track-to-Subject Assignment and Detachment (2026-12-22)

- Researcher confirmed Phase 10.2 on Windows: 94 dedicated tests (26.34 s), 182 combined tests (72.90 s), and **2357 passed, 0 skipped, 0 failed (236.38 s)** in the full suite. All eight previously opt-in checkpoint integrations ran; independent scientific validation remains outstanding.
- Extended project/video-scoped TrackService with explicit assign, reassign and detach operations. Every change requires confirmed=True, current Track revision, reviewer pseudonym and reason; reassignment/detachment require the expected existing Subject ID. Active Tracks and active same-project new Subjects only; an archived previous Subject can be detached or replaced. Invalid/no-change transitions, stale revisions or incompatible linked events are rejected. A Subject may have multiple Tracks within a project; overlap policy, split/merge and deeper integrity checks remain later phases.
- Assignment/reassignment rejects conflicts with any historical linked event's non-null Subject or scope, irrespective of event approval status. Detachment never alters event identities/Track links/times/approval; null historic event Subjects are not filled retroactively. New events infer the active assigned Subject through AnnotationService; direct Track-linked event create/update paths now serialize and validate scope/identity compatibility. No automatic Re-ID linking or silent event relabelling.
- Additive migration 1030a1e00001 creates track_assignment_decisions: previous/new Subject IDs, resulting Track revision, operation, reviewer ID, reason and timestamp. Link update, revision increment and journal insertion are atomic; bounded read-only immutable history is available even for archived Tracks. Existing relationships retained and no fictional audit backfill. Legacy assignment remains compatible before a decision exists, with scope/evidence guards; subsequent changes require TrackService. Legacy hard-deletion of reviewed Tracks or historically referenced Subjects is blocked. Historical Subject IDs are scalar snapshots, not SET NULL references. Service-level journal only: reviewer ID is not authenticated; direct SQL/admin actions and project/video deletion are not prevented; full revision history/undo/redo remains Phase 10.7.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 75 dedicated and 257 combined tests passed; full suite 2431 passed, 1 existing optional trusted pretrained OSNet test skipped (the researcher's source checkpoint unavailable locally), 1 unrelated AnyIO deprecation warning (57.79 s). Isolated PostgreSQL migration fixture preservation, downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2432, all passed if the eight previously enabled checkpoint tests still succeed; otherwise 2424 passed and 8 known skips if all opt-ins are disabled.
- No new requirements or weights. Back up important databases and apply python -m alembic upgrade head before testing. See docs/TRACK_SUBJECT_ASSIGNMENT.md and docs/verification/PHASE_10_3.md. Next planned phase: 10.4 — Track Split and Approved Merge.


## Phase 10.4 — Track Split and Approved Merge (2026-12-22)

- Researcher confirmed Phase 10.3 on Windows: migration to 1030a1e00001 and Alembic check successful; 75 dedicated (36.66 s), 257 combined (150.77 s), and **2432 passed, 0 skipped, 0 failed (236.85 s)** in the full suite with all genuine checkpoint tests enabled. Independent scientific validation remains outstanding.
- Added transactional TrackEditService.split_track/merge_tracks requiring explicit researcher confirmation, pseudonymous reviewer/reason, current source revisions and unused output codes. Split produces two new manual Tracks at a strict interior time. Merge consumes two distinct positive-duration, nonoverlapping same-video Tracks with identical current Subject assignment (including null), under an explicit finite maximum temporal gap (default zero). Outputs inherit the active same-project Subject or null; no auto identity linking, overlap resolution or geometry/visibility interpolation. Source Tracks are archived, retaining original IDs, intervals, metadata, assignments and history; ordinary restore of consumed sources and legacy hard-delete/implicit changes of topology participants are blocked. Active result Tracks retain normal lifecycle and explicit assignment operations.
- All existing linked events are validated within their original source range/scope and checked for Subject consistency, irrespective of event approval status. Whole events move to the compatible result without duplicating or relabelling them; point events exactly at a split go right, events ending at the boundary otherwise go left. A straddling event, contradictory non-null Subject labels within an output or over-budget event count (>10,000) blocks the entire operation. Event IDs, labels, statuses, times, notes and other evidence remain unchanged except Track link and normal update timestamp. The merged envelope across an allowed gap does not claim continuous visibility or behaviour.
- Additive migration 1040a1e00001 introduces track_edit_operations and track_edit_event_moves, storing source/result IDs, consumed revisions, original result codes, input subject, range/cut or actual/allowed gap, researcher decision metadata, counts and per-event old/new Track links. Immutable scoped and paginated lineage reads, atomic edits and rollback; prior assignment decisions are retained without fictional backfill. Track locks in ascending ID order precede Subject/event locks; event repository update/delete now locks old/proposed Tracks before the event and rechecks the observed link to serialize with topology changes. Direct SQL/admin paths may bypass service rules. This is not an authenticated or tamper-proof ledger; full revision history/undo remains 10.7. Downgrade deletes provenance, not the edits.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 101 dedicated and 358 combined tests passed; full regression 2532 passed, 1 existing optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (64.63 s). Isolated PostgreSQL legacy/assignment preservation and populated journal downgrade/re-upgrade successful; Alembic check clean. Expected Windows collection 2533, all passed if the eight previously enabled checkpoint cases still succeed; otherwise 2525 passed and 8 known skips with opt-ins disabled.
- No requirement, checkpoint, model or previous migration changes. Back up important databases and apply python -m alembic upgrade head before testing. See docs/TRACK_SPLIT_MERGE.md and docs/verification/PHASE_10_4.md. Next: Phase 10.5 — Manual Bounding Box Creation and Correction.


### Phase 10.5 — Manual Bounding Box Creation and Correction

Research geometry service, revision journal and migration 1050a1e00001 added. Original detection/tracking data unchanged. CFR frame validation: 26 tests passed locally; PostgreSQL and full regression pending. Split/merge with saved geometry is blocked pending explicit transfer support. See docs/MANUAL_BOUNDING_BOX.md and docs/verification/PHASE_10_5.md.

### Phase 10.6 — Research Track states

Independent researcher-approved visibility and continuity intervals, revision-aware persistence and history. PostgreSQL acceptance pending. See docs/RESEARCH_TRACK_STATES.md.


### Phase 10.7 — Bounding box revision undo/redo (partial)
Persistent compensating box revisions with optimistic concurrency and redo branch invalidation. Other research operations are not yet reversible. PostgreSQL and full regression acceptance pending. See docs/REVISION_UNDO_REDO.md.


## Phase 10.7 Part 2 — Track state undo/redo

Append-only state compensation journal; per-Track undo/redo, overlap-aware effective state resolution, revision protection. PostgreSQL and full regression pending. See docs/TRACK_STATE_UNDO_REDO.md.


## Phase 10.7 Part 3 — Track/Subject Assignment Undo/Redo (2026-12-22)

- Researcher-confirmed Phase 10.7 Part 2: 2601 passing tests, no failures or skips; previous database revision 1071a1e00001.
- Added TrackAssignmentRevisionService for explicit researcher-approved, per-Track LIFO undo/redo of assignment, reassignment and detachment. Original approval decisions remain unchanged. The shared Track revision is checked under lock; normal assignment after undo invalidates the redo branch without deleting journal entries.
- New additive migration 1072a1e00001 creates track_assignment_revisions and a same-Track composite foreign key to original decisions. Each compensation stores its actual before/after Subject IDs, target decision, reviewer, reason, revision and timestamp; link update, revision and journal append are atomic.
- Replayed history is checked before assignment edits. Active same-project target Subjects, linked event compatibility and archived/consumed Track protections remain enforced. Legacy/inherited assignments have no fabricated history. No raw tracker data, Re-ID proposals or behavioural annotations are modified.
- See [Track assignment undo/redo](docs/TRACK_ASSIGNMENT_UNDO_REDO.md) and [verification](docs/verification/PHASE_10_7_PART3.md). No new dependencies or weights. Lifecycle/split/merge undo/redo and unified history remain future work.
- Local verification: 64 dedicated tests passed (2.34 s); 490 related tests passed (21.90 s); full regression 2664 passed, 1 existing optional trusted OSNet checkpoint skip, zero failures (60.73 s). Real PostgreSQL predecessor migration, legacy assignment preservation, empty downgrade/re-upgrade, populated downgrade guard and Alembic check passed. Expected researcher Windows collection: 2665 tests; rerun with the previously configured genuine weights to confirm all pass.

## Phase 10.7 Part 4 — Track lifecycle and split/merge undo/redo (2026-12-22)

- Researcher-confirmed preceding phase: 2665 passing tests, no failures or skips, database revision 1072a1e00001.
- Added append-only lifecycle journalling and researcher-approved undo/redo for Track create (non-destructive archive), update, archive and restore. New normal edits invalidate redo; unrelated revision gaps limit lifecycle replay.
- Added split/merge compensation using original lineage and per-event mappings, stable Track IDs, all participant revision tokens, atomic locking and rollback. Later edits or incompatible evidence block compensation; no raw observations or research labels are rewritten.
- Migration 1073a1e00001 creates track_lifecycle_revisions and track_topology_revisions. Legacy hard deletion is blocked for reviewed or geometry/state-bearing Tracks. No dependency changes.
- See docs/TRACK_LIFECYCLE_TOPOLOGY_UNDO_REDO.md and docs/verification/PHASE_10_7_PART4.md. Geometry/state transfer, arbitrary event reassignment and unified cross-domain undo remain outside this phase.

- Local full regression: 2681 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (62.46 s). Dedicated suite: 17 passed. Empty downgrade/re-upgrade, populated downgrade guard and Alembic metadata check passed. Expected Windows collection with all previously enabled checkpoints: 2682.

## Phase 10.7 Part 5 — Unified revision history and integration testing (2026-12-22)

- Researcher confirmed Phase 10.7 Part 4: 17 dedicated tests, 2682 full-suite tests passed, zero skips or failures, Alembic check clean; commit 00ef9c0.
- Added UnifiedRevisionService: one project/video-scoped, optionally Track/domain-filtered history projection across eight original journal streams (geometry, state, assignment, lifecycle and topology). Keyset pagination, stable timestamp/journal/ID ordering, immutable entries and JSON-compatible serialization; no duplicated journal or invented historical revision tokens.
- Explicit domain-selected undo/redo gateway delegates to existing transactional services and requires researcher approval and current entity revision tokens. Existing domain safety rules remain authoritative. Display chronology is not a global undo stack; cross-domain automatic rollback/rebase is intentionally not implemented.
- Added integration tests covering all domains, pagination, scope, serialization, validation and conflict preservation. No new dependencies or database migrations: head remains 1073a1e00001.
- See docs/UNIFIED_REVISION_HISTORY.md and docs/verification/PHASE_10_7_PART5.md.
- Local verification: 29 dedicated tests passed, 448 related tests passed, full regression 2710 passed and 1 existing optional trusted OSNet checkpoint skip (76.99 s), zero failures. Alembic check clean. Expected Windows collection with all previously enabled checkpoints: 2711.


## Phase 10.8 — Research Track Management Integrity Tests (2026-12-22)

- Researcher confirmed Phase 10.7 Part 5 on Windows: 29 dedicated tests (24.02 s), 448 related tests (94.63 s), and **2711 passed, 0 skipped, 0 failed (328.29 s)** in the full suite, with Alembic check clean and Git working tree clean (commit 2c764de).
- Added read-only PostgreSQL repeatable-read TrackIntegrityService, immutable diagnostic report and JSON CLI (scripts.audit_research_tracks). The scoped audit checks Track/Subject and event integrity, manual geometry, state/assignment/lifecycle journal replay, split/merge provenance and shared revision consistency; it does not repair or mutate data.
- Added 28 acceptance and integrity tests using the real PostgreSQL schema, covering a mixed research workflow, deliberate corruption, cross-video isolation, read-only snapshot, CLI, concurrent assignment versus annotation and protection of original detection/tracking/Re-ID evidence.
- Local verification: 28 dedicated tests passed (4.24 s), 554 combined tests passed (17.74 s), full regression 2738 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (89.19 s); one unrelated AnyIO deprecation warning. Expected Windows collection with all previously enabled checkpoints: 2739.
- Alembic metadata check clean; no schema, dependency, model or checkpoint changes. Head remains 1073a1e00001. See docs/RESEARCH_TRACK_MANAGEMENT_INTEGRITY.md and docs/verification/PHASE_10_8.md. Audit is diagnostic, not exhaustive or tamper-proof; scientific validation remains separate.
- Next planned step: Phase 11.1 — Trajectory data models.


## Phase 11.1 — Trajectory Data Models (2026-12-22)

- Researcher confirmed completion of Phase 10.8 on Windows: 28 dedicated (26.12 s), 554 combined (91.70 s), **2739 passed, 0 skipped, 0 failed (299.34 s)** in the full suite, Alembic clean, Git clean (a886c4f).
- Added `Trajectory` and `TrajectoryPoint` ORM models and immutable `TrajectoryPointData` value object. One trajectory per research Track; current Subject/video are resolved from the Track. Unique frame per trajectory (including inactive points), finite image-pixel coordinates, nominal CFR time, explicit point source and optional inference confidence, source FKs to a tracking observation or historical research box revision, timestamps and positive revision counters.
- Added scoped read-only `TrajectoryRepository` with frame-keyset paging and metadata/source checks. Source validation is not identity confirmation; future approved ingestion/edit services must lock the Track and enforce these checks. No creation/editing service, point history, direction calculation, calibration or GUI is implemented yet.
- Extended Track evidence guards: legacy deletion, interval shrinkage, creation undo, split/merge and topology compensation preserve trajectory evidence; explicit trajectory transfer remains future work. Track archive and Subject reassignment/detachment retain points. Original detection/tracking/Re-ID evidence is not rewritten.
- Additive migration `1110a1e00001` (predecessor `1073a1e00001`): no backfill, legacy data preserved, empty downgrade supported, populated downgrade blocked. Back up important data and apply `python -m alembic upgrade head`. No dependencies or checkpoints changed.
- Local isolated PostgreSQL verification: 68 dedicated tests (3.10 s), 622 related tests (26.32 s), full regression **2806 passed, 1 pre-existing optional trusted OSNet skip, zero failures (82.19 s)**. One unrelated AnyIO deprecation warning. Predecessor migration, downgrade/re-upgrade, populated downgrade guard and Alembic check passed. Expected Windows collection with all previously enabled checkpoints: 2807.
- See docs/TRAJECTORY_DATA_MODELS.md and docs/verification/PHASE_11_1.md. Next: Phase 11.2 — Centre-point and direction calculation.


## Phase 11.2 — Centre-Point and Direction Calculation (2026-12-22)

- Researcher confirmed Phase 11.1 on Windows: 68 dedicated tests (19.27 s), 622 related (102.78 s), **2807 passed, 0 skipped, 0 failed (291.81 s)** full regression; Alembic clean, Git clean (266bee6).
- Added validated XYXY centre calculation and provenance-preserving point conversion; immutable motion policy and segment report with pixel displacement, Euclidean distance, elapsed time, average image-plane speed, direction and unit vector. Angles clockwise from image-right; stationary/near-stationary direction undefined. Missing frames break motion by default; explicit sparse-gap policy computes endpoint averages only, not interpolated observations.
- Added PostgreSQL read-only repeatable-read TrajectoryCalculationService: scoped preview of current approved research-box revisions, explicit completed tracking-run/local-tracker proposals (detection-associated observations only), and analysis of existing active points without overwriting manual coordinates. Frame-window and point limits, nominal CFR/source/geometry validation, strict ordering and provenance preservation. No new assignment, trajectory persistence, revision history or automatic identity approval.
- Local tests: 75 dedicated passed (2.31 s), 697 related passed (20.82 s), **2881 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (71.04 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean before and after tests. Expected Windows collection with all previously enabled checkpoints: 2882.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_CENTRE_DIRECTION.md and docs/verification/PHASE_11_2.md. These are image-plane estimates, not real-world speed, body orientation, behaviour or scientific validation. Reviewed ingestion/editing and calibration remain later work.
- Next: Phase 11.3 — Entry and exit points.


## Phase 11.3 — Entry and Exit Points (2026-12-22)

- Researcher confirmed Phase 11.2 on Windows: 75 dedicated tests (24.05 s), 697 combined (121.74 s), **2882 passed, 0 skipped, 0 failed (314.52 s)** full regression; Alembic clean, Git clean (1055e0e).
- Added immutable endpoint scope/policy/evidence, observed fragments and gap reports. Extracts first and last observed points with source provenance, strict consecutive-frame fragments, gaps and missing-frame counts. Temporal video/window censoring, Track boundary flags and isolated points remain distinct from potential image-boundary entry and exit.
- Image-edge candidates require configurable near-edge band (default 5% of corresponding dimension) and adjacent inward/outward normal displacement (default at least 1 pixel and strictly positive). Multiple corner edges preserved; no interpolation, proof of physical crossing or automatic behavioural event. Internal gap endpoints are never entry/exit candidates, even when a separate motion policy permits sparse displacement.
- Added read-only TrajectoryEndpointService for current research box previews, explicitly selected completed tracking proposals, and existing active stored points. Endpoint analysis uses scope metadata added to the Phase 11.2 report in the same consistent database snapshot, retaining original source/Track revision and requiring no second read or write.
- Local tests: 63 dedicated passed (2.24 s), 760 combined passed (19.68 s), **2944 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (74.38 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean. Expected Windows collection with all previously enabled checkpoints: 2945.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_ENTRY_EXIT.md and docs/verification/PHASE_11_3.md. Actual crossings, scientific validation, approved trajectory writes and geographic/calibrated analysis remain future work.
- Next: Phase 11.4 — Single and multiple trajectory visualisation.


## Phase 11.4 — Single and Multiple Trajectory Visualisation (2026-12-22)

- Researcher confirmed Phase 11.3 on Windows: 63 dedicated tests (15.91 s), 760 combined (99.29 s), **2945 passed, 0 skipped, 0 failed (341.40 s)** full regression; Alembic clean, Git clean (485ae3e).
- Added immutable same-video visual scene, deterministic per-scene Track colors, single/multiple selection and focused-track emphasis, separate layer toggles for paths, points, directions, start/end candidates, gaps and Track/Subject labels. Draw only consecutive fragments, no invented connecting lines; frame-prefix display excludes future point coordinates/cues and labels last observed frame rather than claiming continued observation.
- New read-only multi-Track visualisation service captures source evidence, Track code, current Subject and scope within one PostgreSQL REPEATABLE READ transaction; raw tracking proposals explicitly label Subject unconfirmed. Bound requests to 32 tracks, 10,000 points/Track and 50,000 total, reject duplicate Tracks and inconsistent scope.
- Added reusable offscreen-tested PySide6 TrajectoryView: aspect-fit viewport, original-sized QImage overlay, owned BGR-to-QImage conversion, selection by visible path/point hit testing, stale scene reset. Standalone interactive synthetic demo: python -m scripts.demo_trajectory_visualisation. This is not the final integrated GUI; no editing/annotation persistence or playback scheduler.
- Local tests: 50 dedicated passed (2.81 s), 810 combined passed (20.21 s), **2994 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (80.80 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean. Static and frame-background widget renders inspected locally. Expected Windows collection with all previously enabled checkpoints: 2995.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_VISUALISATION.md and docs/verification/PHASE_11_4.md. Dense label collision avoidance and large-video performance benchmarking remain future work.
- Next: Phase 11.5 — Point editing and deletion.


## Phase 11.5 — Point Editing and Deletion (2026-12-22)

- Researcher confirmed Phase 11.4 on Windows: 50 dedicated tests (19.24 s), 810 combined (106.64 s), **2995 passed, 0 skipped, 0 failed (336.64 s)** full regression; Git clean at e10e098.
- Added researcher-approved TrajectoryPointEditService for stored manual points and explicitly accepted evidence centres, moving coordinates without changing frame/time, logical deletion and point restoration. One point per Track/frame including inactive points; active and consumed Track checks, scoped reads, and optimistic Track/trajectory/point revisions with ordered PostgreSQL row locks.
- Raw tracking observations, research boxes, Subject links and events are not overwritten. New evidence-backed points must match a current approved box or completed nominal tracking/detection evidence exactly. Moving a source-backed point changes its current source to manual while the before/after journal preserves provenance and references.
- Added trajectory_point_revisions (migration 1150a1e00001) with actor, reason, operation, snapshots, revision tokens and deferred evidence FKs. Legacy trajectory data is retained without fabricated history; populated journal downgrade is blocked.
- Added Qt integration helpers for original-image coordinate mapping, visible stored-vertex selection and stale-scene checks. The final mouse-drag editor and revision/recovery UI are not yet integrated.
- Dedicated tests: 30 passed; related tests: 840 passed. Migration upgrade/empty downgrade/re-upgrade and populated downgrade protection verified with real PostgreSQL. No new dependencies or checkpoint changes. See docs/TRAJECTORY_POINT_EDITING.md and docs/verification/PHASE_11_5.md.
- Full local regression: **3024 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (80.59 s)**. Expected Windows with all previously enabled checkpoints: 3025 passed. Alembic check clean after the full suite.
- Next: Phase 11.6 — Trajectory revision and recovery.


## Phase 11.6 — Trajectory Revision and Recovery (2026-12-22)

- Researcher confirmed Phase 11.5 on Windows: 30 dedicated tests (27.80 s), 286 trajectory tests (35.90 s), **3025 passed, 0 skipped, 0 failed (328.45 s)** full regression; Git clean at e2a3d5c.
- Added TrajectoryRevisionService with immutable typed history, read-only historical reconstruction and preview, scoped researcher-confirmed recovery with expected Track/trajectory revisions and ordered point locks. History validates contiguous known versions, point identities and local revisions, operation transitions and evidence links. Legacy baseline is preserved without invented earlier versions.
- Recovery is a compensating append-only revision: all affected points receive new local revisions under one new Track/trajectory revision, old coordinates and visibility can be restored, points added after the target become inactive rather than erased. Prior versions remain available for explicit undo/redo via historical version selection. No-op and stale requests rejected; source evidence and Subject links remain unchanged.
- Migration 1160a1e00001 extends point history with recover operation and recovered_from_revision, preserving prior entries. Downgrade is blocked when recovery history exists. Verified fresh migration, previous-head upgrade, safe downgrade/re-upgrade and populated downgrade protection in real PostgreSQL.
- Results: 22 dedicated tests passed, 862 combined passed; Alembic schema check clean. Conservative whole-trajectory replay bound: 10,000 points / 100,000 journal rows. Explicit recovery API ready; graphical version browser/undo-redo toolbar remains future GUI integration. Service-layer journal is not a tamper-proof database audit log. See docs/TRAJECTORY_REVISION_RECOVERY.md and docs/verification/PHASE_11_6.md. No dependency or model changes.
- Full local regression: **3046 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (86.79 s)**. Expected Windows with previously enabled checkpoints: 3047 passed.
- Next: Phase 11.7 — Calibration-aware movement analysis.


## Phase 11.7 — Calibration-aware Movement Analysis (2026-12-22)

- Researcher confirmed Phase 11.6 on Windows: 22 dedicated tests (49.70 s), 308 trajectory tests (69.34 s), **3047 passed, 0 skipped, 0 failed (335.16 s)** full regression; Git clean at ec65619.
- Added immutable versioned calibration descriptors scoped by project/video, original dimensions and frame interval, with explicit fixed-camera planar-scene confirmation, surveyed control landmarks, independent check landmarks and researcher-declared residual tolerance. Normalized DLT/SVD homography, control and held-out check residuals/RMSE, canonical SHA-256, degeneracy/horizon checks and control-hull restriction. Signed local metre axes; not geographic bearing.
- Added read-only calibrated movement reports preserving original pixel measurements. Ground-contact proposals from source box bottom-centres never count as confirmed; researcher independently reviews contacts on active stored frames with Track revision, reviewer and reason. Manual centres are not assumed contacts. Missing/out-of-region/out-of-interval contacts yield unavailable metric values. Stale or mismatched reviews rejected.
- Metric observed-pair distance (m), speed (m/s), local movement direction, stationary threshold, measured duration and coverage; no interpolation across disallowed gaps or claim of entire path distance from partial coverage. Pixel-only analysis retained when no calibration or reviewed contacts exists.
- Added offline validation CLI and synthetic versioned calibration JSON example (not a real calibration). Calibration and reports are explicit JSON/in-memory inputs/outputs, not persisted in a new DB table. No automatic calibration, lens correction or final GUI; real-scene accuracy must be independently assessed. No migration or dependency changes; head 1160a1e00001.
- Local dedicated tests: 45 passed; combined trajectory, Track, revision and DB regression: 907 passed. Synthetic CLI validated. See docs/TRAJECTORY_CALIBRATION.md and docs/verification/PHASE_11_7.md.
- Full local regression: **3091 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (87.98 s)**; Alembic check clean. Expected Windows with previously enabled checkpoints: 3092 passed.
- Next: Phase 11.8 — Trajectory integration tests.


## Phase 11.8 — Trajectory Integration Tests

- Added four cross-service and Qt integration scenarios and six acceptance-verifier tests. Covers evidence preservation, editing/recovery, gap consistency, stale reviews and scope isolation.
- Added isolated-process acceptance runner with JUnit and native diagnostic checks. See docs/TRAJECTORY_INTEGRATION_TESTS.md and docs/verification/PHASE_11_8.md.
- Local: 34 verifier/calibration tests passed; PostgreSQL/Qt and full regression pending. No dependency or migration changes.


## Phase 12.1 — Behaviour domain interfaces

- Added immutable event drafts and snapshots, explicit validation status, and a storage-independent writer protocol.
- Added an adapter to the existing AnnotationService, preserving pending creation, project scope, inferred subject and caller-owned transactions. Approval is necessary but not sufficient for training eligibility.
- 27 dedicated tests passed locally (24 domain and 3 mocked adapter tests); PostgreSQL and full Windows regression pending. No schema or dependency changes. Phase 11.8 Windows: 3102 passed; native Qt diagnostic 0x8001010d remains unresolved.
- Next: 12.2 — Editable Ethogram definitions and shortcuts.


## Phase 12.2 - Editable Ethogram Definitions and Shortcuts

Added validated editable definitions, dimensions, optional exclusive groups, colours, project-scoped shortcuts, optimistic versions and event-time snapshots. Concurrent and sequential behaviours remain independent events. Legacy historical definitions remain unknown. PostgreSQL migration 1220a1e00001; no new dependencies. Full temporal conflict validation and GUI bindings remain future work. Local domain tests: 10 passed; database integration and migration verification pending.


## Phase 12.3 - Instantaneous and Duration-based Events

Added explicit temporal event constructors, derived event kind, half-open interval queries and scoped overlap predicates. Independent repeated and concurrent events retain subject/track links and pending review. No migration or dependency changes. Local: 56 unit tests passed (22 new); one PostgreSQL integration test pending because DATABASE_URL is unavailable. Windows baseline: 3142 passed; native Qt diagnostic remains open. Next: 12.4 Multi-subject Events.


## Phase 12.4 - Multi-subject Events

- Phase 12.3 Windows acceptance: 3165 passed, no skips; Alembic check clean at 1220a1e00001.
- Added immutable shared-event contracts and transaction-safe creation of one behavioural event with two or more distinct active research Subjects. New project-scoped event_subjects links preserve each person's independent identity and allow overlapping/repeated individual and shared annotations.
- PostgreSQL migration 1240a1e00001 adds a shared-event marker, project-scoped composite foreign keys, uniqueness, no scalar primary identity for shared events and deferred cardinality integrity. Legacy subject queries include shared events; archive retains history and physical subject deletion is guarded. Group-aware video/subject reads retain full membership and existing researcher approval applies to the whole event.
- No dependency changes. No per-participant track/role inference, automatic behaviour classification, participant mutation history or category exclusivity policy in this phase. Researcher-confirmed evidence remains required.
- Local verification: 61 dedicated, 208 combined and 3225 full tests passed; 1 opt-in trusted OSNet checkpoint skip and 1 upstream warning in full regression. Alembic check clean, empty downgrade/re-upgrade and populated downgrade refusal verified. Legacy record preservation and concurrent-delete integrity checked on real PostgreSQL. Windows acceptance pending (3226 expected with checkpoints enabled); prior native Qt diagnostic remains open.
- Details: [Multi-subject events](docs/MULTI_SUBJECT_EVENTS.md), [Phase 12.4 verification](docs/verification/PHASE_12_4.md). Next: Phase 12.5 — Distinct SOCIAL and GROUP operational definitions.


## Phase 12.5 - Distinct SOCIAL and GROUP operational definitions

- Phase 12.4 Windows acceptance: 3226 passed, no skips; Alembic check clean at 1240a1e00001, Git clean at 3121f49.
- Added a proposed versioned protocol: SOCIAL_V1 (observable directed interaction) and GROUP_V1 (observable group coordination or sustained joint activity). Spatial proximity, unconfirmed parallel movement and assumed affiliations are insufficient. The profiles are distinct non-exclusive dimensions; independently supported individual and shared events may coexist.
- Structured researcher-attested evidence includes profile-specific cues and an observation description. Both profiles require at least two identified active research Subjects; SOCIAL allows instantaneous or duration events, GROUP requires positive observed duration. Unidentified counterparts are not inferred. No scientific threshold or automatic classification is introduced.
- Explicit project-scoped install/preview via scripts.install_social_group_ethogram; versioned adoption of existing categories requires researcher action. Migration 1250a1e00001 adds nullable operational_profile and snapshot checks/binding trigger. Unprofiled historical events and existing custom categories remain untouched. Existing profile evidence is preserved on review and definition edits; group-aware revisions remain future work.
- Local verification: 87 dedicated, 295 combined and 3312 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic clean, empty downgrade/re-upgrade, populated downgrade refusal, pre-migration scalar/shared data preservation and legacy review after adoption verified. Windows target: 3313 collected with real checkpoints enabled; acceptance pending. Prior native Qt diagnostic remains open.
- No dependency changes, no change to identity linkage or automatic group recognition. The codebook is a proposed research protocol, not empirical validation. Details: [SOCIAL/GROUP definitions](docs/SOCIAL_GROUP_OPERATIONAL_DEFINITIONS.md), [Phase 12.5 verification](docs/verification/PHASE_12_5.md). Next: Phase 12.6 — Segment association.


## Phase 12.6 - Segment association

- Phase 12.5 Windows acceptance: 3313 passed, no skips; Alembic check clean at 1250a1e00001, Git clean at bce4bd8.
- Logical source-video time/location catalogue service with scoped create/list/edit/delete and read-only event-to-segment resolution. Unique full containment auto-associates ordinary and shared events; ambiguous, cross-boundary and missing matches remain unassigned. Explicit selection and opt-out are supported. Automatic point matching is half-open; explicit endpoints retain historical inclusive semantics. No physical video cutting, automatic event splitting, timestamp rebasing or location inference.
- Added migration 1260a1e00001: optional project/video-scoped segment association, composite FK, index, database guards and captured segment snapshot for newly linked events. Safe catalogue edits preserve historical snapshots; linked deletions, invalid bounds/video changes and unaudited reviewed-link modification are blocked. Existing legacy links retain their original ID and unknown snapshot; invalid historic data stops migration rather than being silently relabelled.
- Pending ordinary/shared association can be set or cleared without changing participants, operational evidence, timing or review status. Segment queries include ordinary/shared events, retaining entire membership. Full audited revisions are deferred to Phase 12.7.
- Local verification: 70 dedicated, 365 combined and 3382 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic clean, empty downgrade/re-upgrade, populated downgrade refusal, invalid historical link refusal and valid legacy link preservation verified. Windows target: 3383 collected with checkpoints enabled; acceptance pending. Prior native Qt diagnostic remains open.
- No dependency changes. Details: [Segment association](docs/SEGMENT_ASSOCIATION.md), [Phase 12.6 verification](docs/verification/PHASE_12_6.md). Next: Phase 12.7 — Validation and revision contracts.


## Phase 12.7 - Validation and revision contracts

- Added overlap diagnostics based on captured ethogram definitions, explicitly exclusive groups, half-open time/point semantics and shared subject or track identity. Independent concurrent and repeated behaviours remain valid. Pending conflicts and exact duplicates warn; exclusive conflicts with approved peers block managed approval.
- Added revision-aware researcher submission/adoption, approval/rejection, full ordinary/shared correction and forward-only historical recovery. Actor/reason/time, before/after content, captured ethogram/location/evidence, members, status, optimistic version and optional recovery source are journaled. Correct/restore return to pending and require fresh approval. Restore uses current valid catalogue references; it does not restore old approval or promise byte-identical historical snapshots.
- PostgreSQL migration 1270a1e00001 adds revision zero for legacy rows and an append-only event revision journal, protected writes and deferred state integrity. Legacy records retain their status until explicitly adopted. Managed writers use READ COMMITTED, caller-owned transactions and per-video serialization. Legacy APIs remain available for unmanaged events only; their writes do not implement this overlap policy. Track topology/cascade changes to managed events fail closed pending integration. No new dependencies, no automatic approval, no authentication or retention workflow.
- Local verification: 45 dedicated, 410 combined and 3427 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic check clean, empty downgrade/re-upgrade, populated downgrade refusal, pre-migration legacy preservation/adoption and concurrent competing managed approvals verified. Windows target: 3428 collected with checkpoints enabled; acceptance pending. Phase 12.6 Windows output not supplied; previous native Qt diagnostic remains open.
- Details: [Validation and revisions](docs/BEHAVIOUR_VALIDATION_REVISIONS.md), [Phase 12.7 verification](docs/verification/PHASE_12_7.md). Next: Phase 12.8 — Behaviour annotation integration tests.


## Phase 12.8 — Behaviour Annotation Integration Tests

- Added eight real-PostgreSQL cross-service workflows for sequential, repeated and concurrent behaviour, instantaneous points, SOCIAL/GROUP membership and evidence, exclusive conflicts, ethogram/location evolution, segment boundary semantics, scope/stale-write rejection, adoption/current approval and caller-owned rollback. Persisted journal chains, membership and deferred database integrity are checked using synthetic observations.
- Added a fail-closed acceptance runner (`python -m scripts.verify_behaviour_acceptance --output data/exports/phase_12_8_acceptance`) with a fresh report directory, explicit required modules/workflows, minimum collection, strict JUnit counter/identity checks, exit-code and native diagnostic detection; 18 verifier tests. The runner is local engineering evidence, not scientific validation or certification of completeness.
- Local software acceptance: 26 new tests passed, 418 behaviour acceptance tests passed (no skips), and 3453 full tests passed with one trusted-pretrained-OSNet opt-in skip and one upstream warning. Alembic checks clean before/after regression at 1270a1e00001. Windows collection target 3454; Windows acceptance pending; Phase 12.7 Windows output not supplied. No dependency, production-code or migration changes.
- Phase 12 backend software integration accepted locally. Managed revisions remain opt-in for legacy events, and current approval is only a prerequisite for dataset eligibility. GUI workflows, automated recognition, scientific field validation, authentication/retention and the prior native Qt concern remain outside this acceptance.
- Details: [Integration tests](docs/BEHAVIOUR_ANNOTATION_INTEGRATION_TESTS.md), [Phase 12.8 verification](docs/verification/PHASE_12_8.md). Next: Phase 13 — Manual Annotation Tools, 13.1 Subject and track selection.


## Phase 13.1 — Subject and Track Selection

- Added immutable, distinct selection contexts/choices/tokens for subject-only, assigned or unassigned track, and multiple subjects. Active project/video scope and inclusive recorded track interval at the playhead are enforced. No identity assignment or visibility inference is made; unavailable linked subjects block track selection.
- Added read-only catalogue and stale-target revalidation (subject/track revisions, assignment, metadata, scope and annotation interval). Optional caller-owned READ COMMITTED write handoff serializes managed video operations and locks Track then ordered Subjects. The existing managed annotation service retains final validation; selection is not authorization or approval.
- Added embeddable PySide6 selection panel, explicit Use selection, clear/reload/mode invalidation and standalone synthetic demo (`python -m scripts.demo_annotation_selection`). Optional live catalogue preview is read-only. Complete GUI/player integration, event editing and timeline controls remain later stages.
- Local software verification: 35 dedicated tests (18 pure contracts, 10 PostgreSQL, 7 Qt) and 311 related tests passed. No dependencies or migrations added. See [Subject and track selection](docs/ANNOTATION_SELECTION.md) and [Phase 13.1 verification](docs/verification/PHASE_13_1.md) for final full regression and limitations. Windows acceptance and research validation remain pending.
- Next: Phase 13.2 — Event Creation and Editing.

- Final local full regression: 3488 passed, one trusted-pretrained-OSNet opt-in skip, one upstream warning; Alembic clean before/after. Windows target: 3489 collected with checkpoints enabled, acceptance pending.


## Phase 13.2 — Event Creation and Editing

- Added immutable manual event commands for instantaneous, duration, ordinary and multi-subject observations. Scope and identity derive from explicitly selected tokens; category definition versions, selection state and expected event revisions are revalidated before saving.
- Added a transaction-aware manual event service using the existing managed revision journal. New and corrected events remain pending; corrections of approved events reopen the approval gate. Sequential, repeated and overlapping annotations are independently stored. SOCIAL and GROUP still require their distinct observed evidence.
- Added an embeddable PySide6 event editor and standalone preview (`python -m scripts.demo_annotation_editor`), with explicit opt-in live database mode, existing managed event loading, segment choices, basic notes/confidence and researcher/reason. Legacy events are not implicitly adopted. See [Manual event editing](docs/MANUAL_EVENT_EDITING.md) and [Phase 13.2 verification](docs/verification/PHASE_13_2.md).
- No new dependencies or migrations. Phase 13.3 will add timeline event operations; advanced notes/confidence, review, undo/redo and workflow acceptance remain in their stated later stages.

### Supplementary desktop design and deployment targets (Phases 18 and 22)

These planned refinements extend the existing 23-phase roadmap without replacing earlier requirements or renumbering stages.

- Proposed Phase 18.0: establish the shared PySide6 desktop design system (typography, spacing, iconography, semantic colours, accessible contrast, focus states and common components).
- Phase 18.1–18.5: integrate a professional, modular research workspace with a central video viewer, resizable panels for Subjects/Tracks, Behaviour/Ethogram, Timeline/Spatial Segments, Review Queue and Research Tools. Support consistent menus, navigation and recoverable workspace layouts.
- Phase 18.6: integrate independent overlay display controls, light/dark/system-following themes, user colour preferences and persistent layout/theme settings.
- Phase 18.7–18.9: responsive background tasks, progress/cancellation, keyboard workflows, session recovery, accessibility/usability and integrated GUI testing.
- Phase 22.4: target native Windows executable/installer, Linux distributable (e.g. AppImage or DEB), and macOS application bundle/DMG where supported. Select packaging tools after platform compatibility assessment; build per OS/architecture, document PostgreSQL/model asset provisioning, and test the actual supported distributions.
- Phase 22.8: clean-environment install, execution, upgrade and platform compatibility acceptance. Signing/notarization and additional platform support depend on available tooling and credentials.

These are planned deliverables, not claims that the final desktop or platform packages already exist. The current Phase 13 widgets are reusable workflow components.

- Local verification: 29 new test cases; 64 focused with selection, 340 combined, 3517 full-suite passed with one existing trusted OSNet opt-in skip and one upstream warning. Final form-layout subset: 20 passed. Alembic checks clean, Windows target 3518 collected; Windows acceptance pending.


## Phase 13.3 — Timeline Event Operations

- Added immutable timeline projections and time-only edit commands with deterministic overlapping-event subrows, subject/track lanes and point markers. A shared event is displayed on each participant's lane but retains one event ID and one revision history.
- Added scoped timeline service for move, resize-start and resize-end, preserving event kind, category snapshot, identity, notes, confidence and evidence. Existing segment links are retained by default; optional conservative reassociation/unassignment is explicit. Stale revision, changed definition, invalid track/identity and out-of-bounds edits fail closed. Operational evidence must be explicitly reconfirmed for a revised interval.
- Added standalone and embeddable PySide6 timeline with selection/picker, colour/status, filter, zoom, scroll, seek signal, drag/resize proposal and precise numeric time input; persistence requires a separate save with researcher and reason. Corrections reopen pending review. No physical deletion or implicit legacy adoption. Rejection, recovery and integrated video/desktop remain later stages.
- Run the non-persistent synthetic preview with `python -m scripts.demo_timeline_editor`; optional explicit live project/video mode is documented in [Timeline event operations](docs/TIMELINE_EVENT_OPERATIONS.md). No new dependencies or migrations.
- Local verification: 39 new cases; 103 focused, 379 combined, 3556 full-suite passed with one existing trusted OSNet opt-in skip and one upstream warning. Final domain/Qt refinement subset: 30 passed. Alembic clean before/after; Windows collection target 3557, acceptance pending. See [Phase 13.3 verification](docs/verification/PHASE_13_3.md).
- Next: Phase 13.4 — Batch Annotation and Keyboard Shortcuts.


## Phase 13.4 — Batch Annotation and Keyboard Shortcuts

- Added bounded, immutable, editable new-observation batch drafts with add/replace/remove/clear, single project/video scope and duplicate protection. Independent overlapping and multi-subject observations remain supported. An atomic batch facade uses the existing managed revision writer, stable lock ordering and all-or-nothing savepoint; partial failure retains draft queue and reports the failing row. Existing revisions are corrected in the established event/timeline editors.
- Added project-scoped versioned single-letter/digit shortcuts, configurable in a reusable editable ethogram panel. The shortcut pad is deliberately focus-scoped, does not intercept text fields, ignores auto-repeat and never commits data. Enter queues a validated draft; explicit Save all commits pending events.
- Added separate editable ethogram tab to add behaviour, rename display name, edit definition/dimension/exclusivity/colour/shortcut, archive and reactivate. Stable codes/profiles and prior observation snapshots remain protected. Conflicting imported shortcut mappings are disabled until repaired.
- Run the synthetic preview (`python -m scripts.demo_batch_annotation`) or explicit live mode. [Batch annotation guide](docs/BATCH_ANNOTATION.md). No new dependencies or migrations.

### Supplementary cross-cutting editability requirement

User requirement: researcher-facing catalogues, workflows, preferences and
data management should not depend on hard-coded choices. Provide add, edit,
remove/deactivate, restore where applicable, search/filter, reset/defaults,
validation and appropriate import/export controls in their relevant modules.
This is a design/acceptance target throughout the 23-phase roadmap, not a
claim that every screen is already implemented.

| Scope | Required management controls / intended integration |
| --- | --- |
| Projects, video metadata, locations and segments | Create/edit, unlink/archive/delete where safe; preserve source media by default; CRUD integrated into the Phase 18 workspace. |
| Subjects, tracks, detections, trajectories | Add/edit/reassign/split/merge/archive or remove erroneous items; preserve provenance and revision recovery; expose existing lifecycle and correction services in Phase 18. |
| Ethogram, behaviour events and annotations | Editable names/definitions/colours/shortcuts/categories; archive/reactivate, create/edit events, reject/restore observations, batch draft editing, timeline and review. Phase 13.4 implements the ethogram/batch components; Phase 13.6–13.8 and 18 expand full workflow. |
| Models, thresholds, training datasets, review queues | Configurable choices and thresholds, add/retire/select compatible versions, review/curate/version datasets, preserve approved provenance; integrate in Phases 14–17 and 18. |
| UI and user preferences | Editable theme/colours, overlay visibility, layout, panel sizes, shortcut assignments and other supported preferences; reset to defaults; Phase 18 design system and integration. |
| Exports and configuration | Choose format, scope, fields, paths and options; validate settings, backup/recovery and platform installation in relevant later phases. |

Stable identifiers, audit records, scientific approval provenance, source
uploads and immutable model artifacts are not arbitrary editable fields.
Where records have dependencies, offer archive/reject/supersede/recover rather
than silent destructive deletion. Actual hard-delete operations must be
explicit, authorized, checked for references and documented, with confirmation
and recoverability where practicable. No arbitrary deletion of research
history or automatic overwriting of original source media. Any restriction,
dependency or not-yet-implemented management control must be visible in the
UI and acceptance documentation.

- Phase 13.4 local verification: 31 new tests; 134 focused, 410 combined and 3587 full-suite passed with one existing trusted OSNet skip and an upstream warning. Final batch/ethogram recheck: 44 passed. Alembic clean, Windows collection target 3588 and acceptance pending. See [Phase 13.4 verification](docs/verification/PHASE_13_4.md).
- Next: Phase 13.5 — Notes and Confidence Fields.


## Phase 13.5 — Notes and Confidence Fields

- Added independently editable notes and confidence fields for managed behavioural events with explicit keep/set/clear operations. Notes support multiline Unicode text; new/changed notes are limited to 10,000 characters, while existing legacy notes can be preserved without truncation. Confidence is optional and finite within [0, 1]; zero and unrated are distinct.
- Added revision-safe metadata-only corrections with a required researcher identifier and reason, preserving the interval, participants, category/segment snapshots and evidence. Successful changes reopen pending review and retain before/after journal history. Confidence filters never imply approval or model calibration.
- Added an independent reusable PySide6 metadata panel and synthetic preview (`python -m scripts.demo_event_metadata`); scoped live mode is documented in [Event metadata](docs/EVENT_METADATA.md). Final integrated desktop remains planned for Phase 18.
- Local software verification: 42 new tests; 176 focused, 452 related, 3629 full-suite passed with one existing trusted OSNet opt-in skip and one upstream warning. Alembic clean before/after; no new dependencies or migrations. Windows collection target 3630, acceptance pending. See [Phase 13.5 verification](docs/verification/PHASE_13_5.md).
- Next: Phase 13.6 — Validation and Approval.


## Phase 13.6 — Validation and Approval

Managed review queue, explicit researcher decisions, stale revision checks, status-only reopening and standalone review panel. See docs/MANUAL_REVIEW.md and docs/verification/PHASE_13_6.md. Focused contract tests passed; live integration and full regression pending.


## Phase 13.7 — Undo/Redo and Revision History

Explicit event history comparison and recovery, latest-correction undo and immediate recovery reversal. Recovery creates a new pending revision with actor, reason and source revision. See docs/MANUAL_HISTORY.md. Target-platform integration verification pending.


## Phase 13.8 — Manual Annotation Integration Tests

Added strict acceptance runner and four cross-service PostgreSQL scenarios. Ten verifier tests and 31 review/history contract tests passed locally. Full regression, PostgreSQL and Qt acceptance remain pending on the target environment. See docs/MANUAL_ANNOTATION_INTEGRATION_TESTS.md.


## Phase 14.1 — Model-independent Behaviour Recognition Architecture

- Researcher-reported Windows Phase 13.8 full regression: 3675 passed in 390.75 s. Independent local Phase 13 acceptance: 287 passed, zero skips or missing modules.
- Added immutable source-window, multi-track observation, RGB/pose/context, model/version/vocabulary and multilabel candidate contracts. Track targets are not subject identity assignments. Independent per-class thresholds retain all raw candidates; no automatic approvals or training eligibility.
- Added pluggable recognition protocol, explicit project/model/version registry, active-catalogue compatibility helper, operational profile checks for SOCIAL/GROUP and deterministic source-input fingerprints. Provenance is in-memory only; the source/weights hashes are caller-supplied and their actual bytes must be verified by future loaders.
- Added synthetic interface demo and 73 contract tests. Local Linux isolated PostgreSQL/offscreen Qt full regression: 3747 passed, 1 existing trusted OSNet opt-in skip, 1 upstream warning, 112.44 s. Alembic clean before/after; Windows collection target 3748, acceptance pending. No new dependencies, migrations or actual trained behaviour models.
- See [Behaviour recognition](docs/BEHAVIOUR_RECOGNITION.md) and [Phase 14.1 verification](docs/verification/PHASE_14_1.md). Scientific accuracy not assessed.
- Next: 14.2 — Subject-centred clip and pose extraction.


## Phase 14.2 — Subject-centred clip and pose extraction

- Researcher-reported Windows Phase 14.1 regression: 3748 passed in 394.90 s.
- Added revision-bound, project/video-scoped, read-only clip plans from active researcher-managed bounding boxes, including explicit gaps, visibility and identity-state recovery. Source video hash, nominal FPS and frame dimensions are checked during sequential decode; confirmed CFR input is required.
- Added bounded frame sampling, aspect-preserving RGB crops, optional multi-track union context, pluggable pose extraction with schema/keypoint confidence validation and Phase 14.1 recognition-window integration. No synthetic observations replace missing targets. The included pose backend is a synthetic test double only; genuine YOLO-Pose/temporal model inference remains scheduled for Phase 14.4.
- Added synthetic CLI example, 44 automated tests and independent synthetic clip-to-recognition smoke check. Local Linux isolated PostgreSQL/offscreen Qt: 117 focused passed; full regression 3791 passed, 1 existing trusted OSNet opt-in skip, 1 upstream warning, 102.10 s. Alembic clean before/after, no dependency or migration changes. Target Windows expected collection: 3792; acceptance pending. Scientific model accuracy not assessed.
- Details: [Behaviour clip extraction](docs/BEHAVIOUR_CLIP_EXTRACTION.md) and [Phase 14.2 verification](docs/verification/PHASE_14_2.md).
- Next: 14.3 — Scikit-learn baselines.


## Phase 14.3 — Scikit-learn behaviour baselines

- Added independent Random Forest, Logistic Regression and SVM duration-window classifiers, reviewed-label contract, grouped leakage checks, held-out metrics and trusted model persistence. Added scikit-learn to the single requirements file. No database approval writes or migration.
- Local 92 focused tests passed; PostgreSQL setup unavailable, full regression pending. Synthetic demo only; scientific validation not assessed. See docs/BEHAVIOUR_BASELINES.md and docs/verification/PHASE_14_3.md.


## Phase 14.3 stability patch

Explicit group-disjoint SVM probability calibration replaces deprecated probability=True. Insufficient independent calibration groups are rejected; retrain old SVM artifacts. Windows native Qt COM and geometry diagnostics remain open; offscreen is diagnostic only. See docs/verification/PHASE_14_3_STABILITY.md.


## Phase 14.4 — YOLO-Pose and temporal model integration

Local trusted YOLO-Pose adapter and experimental single-track multi-label GRU, explicit missing-joint masks, reviewed-label training and group-disjoint validation. See docs/POSE_TEMPORAL.md. Seven focused CPU tests passed; real checkpoint, CUDA and full regression pending. Native Windows COM remains open.


## Phase 14.4.2 — Temporal checkpoint and local pose smoke test

Tensor-only GRU checkpoint save/load with SHA-256, explicit model specification and review references. Existing files are not overwritten. Optional local YOLO-Pose smoke test uses UBAAS_POSE_WEIGHTS and a blank RGB crop; it does not validate pedestrian pose accuracy. CUDA, real pedestrian inference and scientific validation remain pending. Native Windows Qt diagnostic remains open.


## Phase 14.5 — Compatible RGB video experiment
Added experimental TorchVision R3D-18 RGB adapter, strict observed clip preprocessing and masked multi-label loss. Random initialization only; VideoMAE and scientific validation pending. See docs/VIDEO_EXPERIMENTS.md and docs/verification/PHASE_14_5.md.


## Phase 14.6 - Confidence and Temporal Event Generation

Added configurable per-category hysteresis, trailing score smoothing, minimum duration, independent point and duration proposals, strict missing-gap boundaries and evidence provenance. No automatic approval. Overlapping duration evidence is rejected. Focused synthetic tests: 14 passed; full Windows regression and research validation pending. See docs/TEMPORAL_EVENTS.md.


## Phase 14.7 - Per-class event evaluation

Added scoped temporal IoU and point matching, explicit exhaustive review coverage, unknown exclusion, one-to-one matching and per-class/micro/macro metrics. See docs/PER_CLASS_EVALUATION.md. Dedicated tests: 20 passed; full regression pending. Research validation not assessed.


## Phase 14.8 - Prediction Provenance

Content-addressed recognition and temporal proposal snapshots, explicit caller metadata, exclusive file creation and trusted-digest verification. Predictions remain unapproved. See docs/PREDICTION_PROVENANCE.md. Standalone tests passed; integration and scientific validation pending.


## Phase 15.1 — Review Queue

- Windows Phase 14 regression: 3876 passed; 201 focused chapter tests passed.
- Added bounded project-scoped in-memory temporal proposal queue with immutable provenance, duplicate protection, FIFO pagination and filters. No automatic approval or training eligibility.
- 17 local focused tests passed; Windows full regression pending. No migration or dependency changes. Persistence and decisions remain future work. See docs/LEARNING_REVIEW_QUEUE.md.


## Phase 15.2 - Uncertainty, Diversity and Importance Scoring

Added configurable read-only review ranking, uncertainty boundary, video/category coverage proxy, category importance and stable FIFO ties. No automatic approval or training. See docs/LEARNING_PRIORITY.md and docs/verification/PHASE_15_2.md. Local focused integration: 35 passed; full Windows regression pending.


## Phase 15.3 - Researcher review actions

# Review actions (15.3)

ReviewQueue.decide requires explicit confirmation, reviewer, reason, action and expected_revision (zero initially). ACCEPT, REJECT, CHANGE, UNCERTAIN and SKIP remove an item from the pending ranking; REOPEN returns it to pending. Snapshot defaults to all records for backward compatibility; pending_only=True selects pending items. history returns immutable decisions with UTC timestamps. Duplicate enqueue does not reopen. Concurrent decisions at the same revision permit only one writer. History is capped at 1000 decisions per item.

CHANGE requires Correction(category_id, start, end, definition_version). It preserves project, video and tracks and is restricted to the original proposal interval and model label catalog, compatible event kind and target cardinality. Wider edits, new categories, participant changes and operational evidence validation require annotation services. ACCEPT/CHANGE are review decisions, not approved annotations. REJECT does not establish a negative training label. All decisions remain ineligible for training until later eligibility checks. Reviewer identity is caller-supplied, not authenticated. Queue and history are volatile; database persistence, GUI and annotation integration remain open.

Verification: 57 focused tests passed (22 new); full Windows regression pending. No new dependencies or migrations.

## Phase 15.4 — Approved-label Eligibility
Added a read-only matching gate for current ACCEPT/CHANGE decisions and supplied approved annotation evidence. Checks review revision, project, video hash, tracks, category definition and exact interval. Reject/uncertain/skip/reopen never qualify. A successful match is not training authorization: trusted database adapter, annotation freshness, subject resolution, operational evidence and dataset quality checks remain required. No migration or dependency changes. Local reconstructed chapter 15 suite: 77 passed (20 new). Windows regression pending.


## Phase 15.5 — Active Learning Experiments

Added synthetic binary active learning benchmark with five acquisition strategies, fixed development evaluation, group/video leakage checks, budgets and learning curves. Local isolated tests: 16 passed; synthetic demo executed. Windows regression pending. No new dependencies or migrations. Real approved dataset integration and scientific validation remain open. See docs/LEARNING_EXPERIMENTS.md.


## Phase 15.6 - Training and Evaluation Orchestration

Added synthetic offline binary training and independent development evaluation, immutable run reports and leakage checks. No automatic approval or production training. 15 new tests; 108 learning tests passed locally. Windows regression pending. See docs/LEARNING_ORCHESTRATION.md.


## Phase 15.7 — MLflow Tracking

Added local SQLite MLflow tracking for offline training reports, parameters, metrics and JSON artifacts. No model approval or activation. See docs/LEARNING_MLFLOW.md. Six mock tests passed; real MLflow integration awaits target verification.


## Phase 15.8 — Model Approval, Versioning and Rollback

Adds a process-local, project/model-family scoped offline registry with immutable reports, SHA256 compatible with MLflow report tags, explicit registration, approval/rejection, activation and rollback, optimistic revisions and UTC decision history. Approval requires the configured F1 criterion; activation is separate. Rollback targets an older previously active approved version. No production authorization, persistent registry, MLflow registry integration, authenticated reviewers or real-data validation. Rejected versions remain historical. No dependency or migration changes.


## Phase 16.1 — Dataset manifests and sample references

Windows phase 15.8 regression confirmed: 4007 passed. Added immutable project-scoped sample references and canonical JSON manifests with SHA256, event revision, video hash, subject/track IDs, category definition version and timestamps. One reference per event per manifest; simultaneous labels use separate event IDs. References are not approved training data. No database extraction, media copying, splitting, persistent version registry or training authorization. No new dependencies or migration. 20 dedicated tests passed locally; Windows regression pending (4027 expected). See docs/DATASET_MANIFEST.md.


### Phase 16.2 — Approved Annotation Extraction
Read-only PostgreSQL snapshot adapter, current managed approval matching, conservative subject/track checks, video hashing and exclusion reports. No automatic training authorization. Local row-adapter and manifest tests: 40 passed; live PostgreSQL verification pending. See docs/DATASET_EXTRACTION.md.


## Phase 16.3 — Clip and Pose Dataset Preparation

Added manifest-bound RGB/Pose preparation using existing ClipPlan and extractor, explicit CFR event ranges, track/source checks, coverage and provenance. Positive labels only; no training authorization. 12 new tests; 52 dataset tests passed locally. Real decoder/pose integration and persistent dataset export remain pending. No new dependencies or migrations.


## Phase 16.4 — Video, Subject and Independent-range Splitting

Implemented deterministic group-preserving train/validation/test reference splitting, configurable ratios, seed and temporal gap, manifest-bound fingerprint and explicit insufficient-group failure. See docs/DATASET_SPLITTING.md. No training authorization or new dependencies. 21 new tests; full regression pending.


## Phase 16.5 — Leakage Checks

Independent reference partition audit with immutable findings, SHA256 report, membership and identity checks, source hash and temporal conflict detection. Shared source warnings in non-video modes; no automatic training authorization. See docs/DATASET_LEAKAGE.md and docs/verification/PHASE_16_5.md.


## Phase 16.6 — Class Distribution Analysis

Added version-aware positive-event counts, point-event counts, summed durations, distinct research subjects and source hashes, rare/absent class reporting and partition imbalance statistics. Optional split requires passing independent leakage audit. Immutable JSON report with SHA256; no training authorization. 17 new tests, 98 combined passed locally. No new dependency or migration. Co-occurrence and actual clip coverage remain separate tasks.


### Phase 16.7 — Dataset Versioning and Provenance

Hash-linked reference bundles, explicit researcher confirmation, event changes, fresh leakage and distribution reports, exclusive JSON export. No automatic training authorization or persistent registry. See docs/DATASET_VERSIONING.md.


## Phase 16.8 — Dataset Validation Tests

Added five cross-stage integration tests and an explicit chapter 16 acceptance verifier with log, JUnit XML and JSON evidence. Local chapter suite: 129 passed. Windows regression and scientific validation remain separate. No dependency or migration changes.


## Phase 17.1 — Behaviour Frequency and Duration

Added versioned-class event counts, positive-duration descriptive statistics, per-video and per-subject interval unions, concurrent video duration, explicit observation coverage and rates, canonical JSON and SHA256 provenance. See docs/BEHAVIOUR_FREQUENCY.md and docs/verification/PHASE_17_1.md. No new dependencies or migrations. Local verification: 42 passed; Windows full regression pending.


## Phase 17.2 — Subject-level Summaries

Added subject-level event, duration, concurrent-class and participation statistics with explicit subject observation exposure and immutable JSON provenance. Group events counted once per participant; group track ownership not inferred. See docs/SUBJECT_SUMMARY.md. 18 new tests; 60 combined passed locally; full regression pending.


## Phase 17.3 — Spatial Segment Comparisons: explicit sample-hash assignments, nonoverlapping observation windows, per-segment frequency/duration, zero counts, rates and unassigned events. Half-open point boundaries; no automatic assignment, geographic inference or database validation. 17 new tests; 77 combined passed locally. No dependencies or migration. Full Windows regression pending.


### Phase 17.4 — Temporal Distributions

Implemented `src/analysis/temporal_distribution.py` with explicit video-relative bin edges, half-open observation windows, union exposure, onset and active-event counts, clipped event durations, distinct subjects, versioned classes, concurrent video duration and tied peak onset bins. Reports are immutable, canonical JSON with SHA256; never training authorization.

Rates use observed video-seconds, not person-time. Missing exposure yields null rates. Events must be fully covered; terminal point events are rejected. Multiple videos are pooled by elapsed time, not synchronized clock time. Zero counts refer only to manifest contents. Duration sums may overlap. Observation and approval freshness are not independently verified. No wall-clock mapping, inference, GUI, database changes or dependencies. Work and report size are bounded at one million bin contributions/cells respectively; large datasets require further benchmarking.

Verification: 22 new tests; 99 combined tests passed with FutureWarning treated as error. Full Windows regression expected 4215, not executed here.


### Phase 17.5 — Trajectory and Entry/Exit Analysis

Added read-only trajectory summaries, conservative endpoint candidates, gap-aware pixel movement and optional independently checked metric movement from reviewed ground contacts. See docs/TRAJECTORY_SUMMARY.md and docs/verification/PHASE_17_5.md. No dependency or migration changes.


## Phase 17.6 — Social Interaction Analysis

Phase 17.6 adds versioned SOCIAL/GROUP descriptive summaries from DatasetManifest. Explicit category/version mapping is required. SOCIAL edges represent shared event membership, not verified dyadic ties; GROUP has no pair projection. Density uses participating subjects only. Durations are summed and unioned per video for participants and edges; point events count but contribute no duration. Empty configured classes are retained. No observation rates, database approval refresh, spatial comparison, or scientific validation. Maximum one million membership/pair contributions. No new dependencies or migrations.


## Phase 17.7 — Heatmaps and Research Plots

Added bounded image-coordinate point-count heatmaps, versioned class filtering, headless PNG/SVG frequency, duration and temporal plots, source hashes and exclusive export. No inferred occupancy or metric density. See docs/RESEARCH_PLOTS.md and docs/verification/PHASE_17_7.md. No dependency or migration changes.


## Phase 17.8 - Statistical and Coordinate Validity Checks

Added read-only reproducibility audits for all seven analysis report types, canonical byte comparison, optional expected SHA256 and explicit scientific-validation limitations. 22 new tests; reconstructed subset 209 passed. Full Windows regression pending. No new dependencies or migrations. See docs/ANALYSIS_VALIDITY.md and docs/verification/PHASE_17_8.md.


## Phase 18.0 — Video-first Research Workflow and GUI Architecture

Phase 18 redesign starts from the accepted Phase 17.8 archive on
`feature/phase18-redesign`. The new framework-independent workspace controller
manages explicit project/video scope, decoded frame identity, stale responses,
manual/semi-automatic/automatic mode selection, and existing annotation
SelectionToken integration. No inference, persistence, new GUI window or migration
is introduced at this stage. Existing research modules are retained.

- [Architecture](docs/PHASE_18_ARCHITECTURE.md)
- [Source audit](docs/PHASE_18_SOURCE_AUDIT.md)
- [40-stage roadmap](docs/PHASE_18_ROADMAP.md)
- [Persian workflow guide](docs/PHASE_18_WORKFLOW_FA.md)
- [Verification](docs/verification/PHASE_18_0.md)

Targeted tests: `python -m unittest discover -s tests -p test_phase18_workspace.py -v`
(39 locally passed). Synthetic preview: `python -m scripts.demo_phase18_workspace`.
Do not run the full database-backed suite until Phase 18.1 isolation is accepted.


## Phase 18.1 — Database Isolation and Application Configuration

Fail-closed test DB and storage isolation, dedicated Docker service, real server identity checks, and pre-collection protection. Fresh local PostgreSQL 16.2 migration through 1270a1e00001 succeeded.

See [verification](docs/verification/PHASE_18_1.md).


## Phase 18.2 — Professional GUI Design System

An original Qt design system with light/dark/system palettes, keyboard focus, disabled controls and adjustable font size. Theme state is applied at application level; persistent shell preferences follow.

See [verification](docs/verification/PHASE_18_2.md).


## Phase 18.3 — Main Window and Dockable Workspace

One PySide6 main window, named movable dock panels, menus and toolbar, persistent layout, reset, theme choices and a single workspace controller. Launch python -m src.gui.desktop. Fixed Qt enum conversion discovered by the mode-switch test.

See [verification](docs/verification/PHASE_18_3.md).


## Phase 18.4 — Project Management

Persistent project catalogue with revision-based edit conflicts, non-destructive archive/restore and a project dock for creation, filtering, opening and editing by name. Migration 1840a1e00001.

See [verification](docs/verification/PHASE_18_4.md).


## Phase 18.5 — Video Import and Media Management

Real OpenCV media import, scoped video catalogue, byte SHA256 identity, non-destructive archive/restore and managed-storage relink of identical content. Existing missing legacy videos without verifiable bytes cannot be relinked automatically. Migration 1850a1e00001.

See [verification](docs/verification/PHASE_18_5.md).


## Phase 18.6 — Research Scope and Study Configuration

Named project/video display and a persisted researcher identifier validated before research commands. Identity label is not authentication; video frame authority still comes from decoder in 18.8.

See [verification](docs/verification/PHASE_18_6.md).


## Phase 18.7 — Project Explorer and Research Data Browser

Scoped, searchable read-only tree for subjects, versioned ethogram names, tracks, events and segments. Controls refresh explicitly and cap each group at 1,000 records. Scope or research changes clear obsolete entries.

See [verification](docs/verification/PHASE_18_7.md).


## Phase 18.8 — Advanced Video Playback and Navigation

Registered-video viewer uses existing OpenCV engine, verified content hash when available, metadata comparison and explicit CFR assumption. Playback, speed, frame seeking, stepping, loop and frame/time status all share the workspace controller. Native VFR timing and background decode are not implemented.

See [verification](docs/verification/PHASE_18_8.md).


## Phase 18.9 — Interactive Video Canvas Pan and Zoom

QGraphicsView original-pixel canvas with cursor-anchored zoom, drag pan, fit/reset and fullscreen. Transforms persist across same-sized decoded frames and remain separate from research coordinates.

See [verification](docs/verification/PHASE_18_9.md).


## Phase 18.10 — Interactive Selection and Bounding Box Editor

Frame-bound rectangle drafts in original image coordinates; mouse drawing, drag/move, corner resize, preview and Delete/Escape, with clipped bounds and stale-context rejection. Drafts are deliberately not persisted until the track lifecycle stage.

See [verification](docs/verification/PHASE_18_10.md).


## Phase 18.11 — Overlay and Visualization

Togglable observed research boxes, stable track colours/labels and recent observed centre paths. Missing frames break paths rather than creating implied positions. Overlays read scoped active PostgreSQL geometry and remain independent of rectangle drafts.

See [verification](docs/verification/PHASE_18_11.md).


## Phase 18.12 — Advanced Canvas Tools and Linked Crop View

Linked magnified crop and pixel width/height/diagonal readout. The auxiliary view follows the same decoded frame and clears on draft change. Independent multi-camera synchronization and calibrated rulers are not supplied.

See [verification](docs/verification/PHASE_18_12.md).


## Phase 18.13 — Interactive Subject Management

Subject dock reuses SubjectService and AnnotationSelectionService for create, edit, archive, restore, explicit current-frame selection and clearing identity. Researcher-controlled identity remains distinct from algorithm detections.

See [verification](docs/verification/PHASE_18_13.md).


## Phase 18.14 — Dynamic Track Lifecycle

Atomic Start Track creates the research Track, first observed box and optional approved Subject assignment in one outer transaction using existing services. Persistent capture journal separates open/closed state, observed final box, lost and video-end reasons. Save keyframe advances interval; final exit requires visible geometry. Split/merge and advanced topology UI remain unconnected. Migration 18140a1e0001.

See [verification](docs/verification/PHASE_18_14.md).


## Phase 18.15 — Manual Tracking and Keyframe Interpolation

Persistent reviewed box correction/delete/restore and undo/redo via existing services, with capture boundaries protected. Linear interpolation is a dashed non-authoritative preview only, limited to bracketed short gaps without visibility uncertainty; no inferred observation is saved as observed.

See [verification](docs/verification/PHASE_18_15.md).


## Phase 18.16 — Trajectory and endpoint inspection

The desktop can inspect observed centre points and gap-aware endpoint evidence, explicitly store a centre at the displayed frame, move it, delete or restore it using the existing revision-aware trajectory service. Multi-track plot editing and calibrated metric analysis remain outside this increment.

See [verification](docs/verification/PHASE_18_16.md).


## Phase 18.17 — Logical spatial segments and calibration preview

Scoped creation and stale-safe editing of unreferenced logical segments, frame-time capture, and validation of a local independently checked planar calibration specification. Referenced segments cannot be altered by this panel. Polygon editing and persistent calibration history are not implemented.

See [verification](docs/verification/PHASE_18_17.md).


## Phase 18.18 — Editable desktop ethogram

Integrates versioned project-scoped behaviour creation, editing, archival/reactivation, definition, dimensions, colour and shortcut metadata. SOCIAL and GROUP defaults can be explicitly installed. Actual shortcut dispatch is not implemented here.

See [verification](docs/verification/PHASE_18_18.md).


## Phase 18.19 — Dynamic manual behaviour annotation

Existing selection and event-editing panels connected to scoped transactional save. Independent unsaved duration drafts survive frame navigation, require fresh explicit identity at the end, and support overlapping behaviour dimensions. Point, duration, participant, notes, confidence and operational evidence are handled by existing contracts. Drafts are process-local; persistent draft recovery and automatic shortcut dispatch remain pending.

See [verification](docs/verification/PHASE_18_19.md).


## Phase 18.20 — Integrated multi-lane timeline

The existing lane-based timeline now displays scoped managed annotations and playhead, seeks the video, and saves reviewed time-only move/resize corrections as new pending revisions. The desktop uses tabified side docks and a bottom timeline. Splitting one event into two remains pending.

See [verification](docs/verification/PHASE_18_20.md).


## Phase 18.21 — Review and history integration

Connects annotation review, validation findings, reject/approve/reopen and revision history to the selected video through existing services. Historical restore and undo/redo append pending revisions. Unsaved duration drafts require confirmation at application close. Batch review and complete acceptance remain pending.

See [verification](docs/verification/PHASE_18_21.md).


## Phase 18.21.1 — Research Workspace Upgrade (integration candidate)
An incremental redesign improvement package on the Phase 18.21 base. It adds video-local subject membership, colour-aware geometry proposal review, atomic box/centre saves, Ethogram exchange and audited desktop history, keyboard command profiles, quick annotations and live track-aware timeline editing. See [workspace guide](docs/PHASE_18_21_1_WORKSPACE_UPGRADE.md), [verification](docs/verification/PHASE_18_21_1.md) and [all 148 backlog requirements](docs/verification/PHASE_18_21_1_FIX_MATRIX.csv).
This release candidate is not yet a full V2 acceptance: 40 requirements have substantial candidate implementations; 68 are partial; 33 remain open; five are retained baseline/extension entries and two are consolidated references. Only 15 portable tests and syntax compilation have been executed in the packaging environment. PostgreSQL, full regression, genuine models and native Windows acceptance are pending. Apply the migration to the isolated test DB first.

## Phase 18.21.2 — Cumulative Research Workspace Corrections

Integration candidate extending Phase 18.21.1: persistent duration drafts, hierarchical and typed Ethogram metadata, alternate behaviour shortcuts, capture reopen history, shared subject colours, transactional geometry and review batches, trajectory recovery, timeline fit/loop/filter controls, workspace profiles, and read-only research quality reporting. See [workspace guide](docs/PHASE_18_21_2_RESEARCH_WORKSPACE.md), [verification](docs/verification/PHASE_18_21_2.md) and [148-item status matrix](docs/verification/PHASE_18_21_2_FIX_MATRIX.csv). PostgreSQL and native GUI acceptance remain pending; not all backlog items are closed.

## Phase 18.21.3 — Workspace correction and continuity review (integration candidate)

Adds persistent timeline lane controls, observed-frame coverage, atomic batch
timeline corrections, explicit cross-domain recovery, A/B revision comparison,
observed track extension, audited subject attributes and conservative identity
split/merge, anchored interpolation controls, overlay profiles, and a desktop
review queue for existing continuity hypotheses. The original annotation and
research validation services remain authoritative. New Alembic head:
`18213a1e0001`. Portable acceptance: 52 cumulative cases passed. Windows
PostgreSQL/Qt integration, full regression, native GUI and real-model checks
remain pending. Not all backlog requirements are complete; see traceability.

- [Workflow and limitations](docs/PHASE_18_21_3_RESEARCH_WORKSPACE.md)
- [Verification](docs/verification/PHASE_18_21_3.md)
- [148-item status matrix](docs/verification/PHASE_18_21_3_FIX_MATRIX.csv)

## Phase 18.21.4 — Cumulative workspace correction candidate

- Adds CSV/Excel column mapping, sortable/filterable Ethogram catalogue,
  selected definition export and direct annotation-to-Ethogram navigation.
- Adds typed subject fields and atomic bulk field patches.
- Adds conservative audited duration partition, retains same-video timeline
  selection and view, and includes subject/shared active behaviour labels.
- Expands quality filtering/CSV, review navigation, configurable keyframe
  commands and time display preferences.
- No new migration; head remains `18213a1e0001`.
- 65 portable tests passed. PostgreSQL/Qt and real desktop/model acceptance
  pending for this revision. Remaining partial requirements are recorded.

[Workflow](docs/PHASE_18_21_4_RESEARCH_WORKSPACE.md) ·
[Verification](docs/verification/PHASE_18_21_4.md) ·
[148-item matrix](docs/verification/PHASE_18_21_4_FIX_MATRIX.csv)

## Phase 18.21.5 — Cumulative research workspace corrections (candidate)

Adds multi-stroke keyboard profiles and prefix conflict checks, versioned
Ethogram templates and preview validation, bulk definition metadata and
field-level revision comparison, persistent scoped timeline creation lanes,
exact frame entry, explicit timeline-to-form draft transfer, conservative
pending event merge, observed capture-boundary duration closure, and
trajectory point placement choices. No schema or model change.

Portable acceptance: 85 tests passed; newly supplied PostgreSQL/Qt integration
tests and Windows native GUI acceptance remain pending. Of 148 backlog rows,
86 have source implementation candidates (not native acceptance), 57 remain
partial, three are baseline-only and two are reference items.

[Workflow](docs/PHASE_18_21_5_RESEARCH_WORKSPACE.md) ·
[Verification](docs/verification/PHASE_18_21_5.md) ·
[FIX-001–148 matrix](docs/verification/PHASE_18_21_5_FIX_MATRIX.csv) ·
[Remaining register](docs/verification/PHASE_18_21_5_REMAINING.csv)

## Phase 18.21.6 — Consolidated workspace correction candidate

The actual 18.21.5 Hotfix 1 Git base is preserved. Multi-step timeline
corrections now accumulate against the latest draft, across multiple events;
Apply selected or Apply all commits final intervals with optimistic revision
checks. Adds video metadata/description and multi-import, independent
linked/frozen frame view, direct observed geometry editing, independent
point acceptance, local OSNet comparison, and additional catalogue, review
and quality tools. Alembic head: `18216a1e0001` (nullable video description).
No bundled weights or media.

Portable cumulative tests: 95 passed; isolated PostgreSQL/Qt and Windows
native regression remain **pending**. This package addresses all twenty
groups in the assessment, but remaining partial requirements are explicitly
recorded.

[Workflow](docs/PHASE_18_21_6_RESEARCH_WORKSPACE.md) ·
[Verification](docs/verification/PHASE_18_21_6.md) ·
[20-group assessment](docs/verification/PHASE_18_21_6_GROUP_ASSESSMENT.md) ·
[148-item matrix](docs/verification/PHASE_18_21_6_FIX_MATRIX.csv)

### Phase 18.21.6 Hotfix 1 — Compact timeline and direct proposal review

The timeline uses horizontal, wrapping control rows. Geometry proposals
can be moved or resized directly, and their Accept/Edit/Reject toolbar can
be independently dragged out of the way. Accept records factual audit
metadata without a repetitive free-text prompt. Destructive and explicit
revision safeguards remain intact. No schema or model changes.
See [native acceptance](docs/verification/PHASE_18_21_6_HOTFIX_1.md).

### Phase 18.21.6 Hotfix 2 — Adaptive docked workspace

Native dock separators resize the left, right and timeline areas. Shared
scroll hosts keep dense panels usable, responsive control rows wrap, and
the main/linked video views refit proportionally while preserving manual
zoom and pan where possible. View includes a numeric dock resize command;
existing layout persistence is retained. No schema or model changes.
[Verification and GUI checklist](docs/verification/PHASE_18_21_6_HOTFIX_2.md).
Native Windows acceptance is pending.
