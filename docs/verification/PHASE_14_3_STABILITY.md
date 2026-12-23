# Phase 14.3 stability patch

SVM uses explicit sigmoid calibration with an SVC pipeline and grouped out-of-fold predictions. Connected components of review group, scoped video ID and video hash stay together. Up to five folds are attempted, with both classes required on both sides; insufficient independent data is rejected. Subject separation depends on correct researcher-supplied group IDs. Retrain old SVM artifacts. No dependency or migration changes.

Windows native COM 0x8001010d remains unresolved. User reports 7/17 passing native tests with diagnostic, 7/17 passing offscreen without COM diagnostic, and a passing standalone Qt smoke test. Offscreen emits font/layout diagnostics; it is not native acceptance. Do not set windows:nomime or point QT_QPA_FONTDIR at all Windows fonts. No production GUI changes or diagnostic suppression. Native geometry warning remains open.

Local focused verification: Python 3.13, sklearn 1.8.0, 22 baseline tests passed with FutureWarning treated as error. Windows sklearn 1.9.1 and full regression pending. Research validation not assessed.
