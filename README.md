# UBAAS
## Urban Behaviour Analysis and Annotation System

**An Extensible, Research-Oriented Platform for Urban Pedestrian Behaviour Analysis, Video Annotation, Trajectory Tracking, and Human-in-the-Loop Machine Learning**

---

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