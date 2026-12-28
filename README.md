# Mobile Cell KPI Simulation & Anomaly Detection Pipeline

Ενιαίο pipeline σε Python για συνθετική προσομοίωση KPIs κυψέλης κινητών επικοινωνιών, ανίχνευση ανωμαλιών μέσω Z-score (χωρίς χρήση ετικετών `is_anomaly`), στοχευμένη τεχνική διάγνωση ανά σενάριο και οπτικοποίηση χρονοσειρών.

> **Διαφάνεια & Περιορισμοί:** Όλα τα δεδομένα είναι συνθετικά και η διάγνωση λειτουργεί ως ενδεικτική υποβοήθηση ανάλυσης — δεν υποκαθιστά πραγματικά εργαλεία O&M/NOC, RF planning ή επιτόπιο έλεγχο δικτύου.

## Γρήγορη Επισκόπηση

- **Τι αποδεικνύει:** Ικανότητα σχεδιασμού επαναλήψιμου data pipeline με έλεγχο εγκυρότητας παραμέτρων, domain-aware λογική σεναρίων (τηλεπικοινωνίες), αξιολόγηση έναντι ground truth (`TP`, `FP`, `FN`) και καθαρή τεκμηρίωση.
- **Stack:** Python (Standard Library: `csv`, `datetime`, `math`, `random`), `pandas`, `matplotlib`.
- **Έξοδοι ανά εκτέλεση:** Το `run_pipeline.py` παράγει τοπικά `cell_metrics.csv` και `cell_kpis_overview.png` στο root (αγνοούνται από το Git μέσω `.gitignore`) και εκτυπώνει αναλυτική αναφορά διάγνωσης στο Terminal. Στο GitHub διατηρούνται στατικά δείγματα μέσα στον φάκελο `examples/`.

## Αρχιτεκτονική & Δομή Φακέλου

```text
Mobile_Network/
├── .gitignore
├── README.md
├── requirements.txt
├── run_pipeline.py
└── examples/
    ├── cell_kpis_overview.png
    └── cell_metrics.csv
```

Η εκτέλεση περνάει από τέσσερα διακριτά στάδια μέσα στο `run_pipeline.py`:
1. **`validate_config()`**: Ελέγχει ημερομηνία, διάρκεια, βήμα δειγματοληψίας, όρια ωρών αιχμής, `RANDOM_SEED` και πιθανότητες πριν ξεκινήσει η προσομοίωση.
2. **`generate_dataset()`**: Παράγει χρονοσειρά KPIs (`connected_users`, `throughput_mbps`, `latency_ms`, `packet_loss_pct`, `sinr_db`, `is_anomaly`) με ζώνες αιχμής, νυχτερινή μείωση και τρία σενάρια ανωμαλιών.
3. **`analyze_anomalies()` & `diagnose_row()`**: Υπολογίζει Z-scores χωρίς τη στήλη `is_anomaly`, συνθέτει διάγνωση & πρώτο έλεγχο ανά περιστατικό και συγκρίνει με το ground truth.
4. **`plot_kpis()`**: Δημιουργεί διάγραμμα τριών συγχρονισμένων ζωνών με legends και δυναμική κλίμακα χρόνου.

## Σενάρια Ανωμαλιών & Μετρικές

| Σενάριο / Δείκτης | Συμπεριφορά στα KPIs | Ενδεικτικός πρώτος έλεγχος |
| :--- | :--- | :--- |
| **`interference`** | Πτώση `SINR`, αύξηση `packet_loss_pct` & `latency_ms`, πτώση `throughput_mbps` | Ραδιοπαρεμβολές, RF/κεραίες, ποιότητα ζεύξης |
| **`congestion`** | Αυξημένος φόρτος χρηστών σε αιχμή, πτώση `throughput_mbps` & άνοδος `latency_ms` | Χωρητικότητα κελιού, κατανομή πόρων, load balancing |
| **`backhaul_link`** | Αυξημένο `packet_loss_pct` & `latency_ms` χωρίς κατάρρευση `SINR` | Transport/backhaul ζεύξη, κάλυψη/εμβέλεια, ουρές κόμβων |

## Εγκατάσταση & Εκτέλεση

```bash
py -m pip install -r requirements.txt
py run_pipeline.py
```

## Παράμετροι Χρήστη (`run_pipeline.py`)

Όλες οι ρυθμίσεις βρίσκονται συγκεντρωμένες στο `USER CONFIGURATION` στην κορυφή του `run_pipeline.py`:

- `START_TIMESTAMP`: Ημερομηνία και ώρα έναρξης (`"YYYY-MM-DD HH:MM"`).
- `NUM_DAYS`: Διάρκεια προσομοίωσης σε ημέρες (`>= 1`).
- `INTERVAL_MINUTES`: Βήμα δειγματοληψίας σε λεπτά (π.χ. `15`, `30`, `60` — πρέπει να διαιρεί ακριβώς το 24ωρο).
- `RANDOM_SEED`: `None` για τυχαιότητα σε κάθε εκτέλεση ή ακέραιος (π.χ. `42`) για αναπαραγωγιμότητα.
- `PEAK_WINDOWS`: Ζώνες αιχμής στη μορφή `(ωρα_εναρξης, ωρα_ληξης, συντελεστης_εντασης)`. Προεπιλογή: `[(11, 14, 0.65), (19, 22, 1.00)]`.
- `MIN_USERS`, `BASE_DAY_USERS`, `PEAK_EXTRA_USERS`, `USER_NOISE_STD`: Προφίλ βάσης, αιχμής και διακύμανσης χρηστών.
- `ANOMALY_PROB`, `ANOMALY_WEIGHTS`: Συνολική πιθανότητα ανωμαλίας και σχετικά βάρη σεναρίων. Το λεξικό `ANOMALY_WEIGHTS` δεν τροποποιείται μόνιμα· κατά την επιλογή σεναρίου στη `choose_anomaly_scenario()`, το βάρος του `congestion` πολλαπλασιάζεται επί `1.35` αν `connected_users >= 130` ή επί `0.70` διαφορετικά.
- `CSV_OUTPUT`, `PLOT_OUTPUT`: Ονόματα παραγόμενων αρχείων.

## Δείγμα Αποτελέσματος

![Mobile Cell KPIs Overview](examples/cell_kpis_overview.png)

Το αντίστοιχο αρχείο συνθετικών δεδομένων είναι διαθέσιμο στο [`examples/cell_metrics.csv`](examples/cell_metrics.csv).

Ενδεικτική μορφή αναφοράς στο Terminal από το συνημμένο `examples/cell_metrics.csv` (`2026-12-28`, `1 ημέρα`, βήμα `30 λεπτά` — τα ακριβή νούμερα διαφέρουν σε κάθε τρέξιμο λόγω τυχαιότητας όταν `RANDOM_SEED = None`):

```text
=== ΑΝΑΦΟΡΑ ΑΝΙΧΝΕΥΣΗΣ & ΔΙΑΓΝΩΣΗΣ (ΧΩΡΙΣ is_anomaly) ===
Σύνολο δειγμάτων: 48
Εντοπισμένες ανωμαλίες: 4

[1] 2026-12-28 05:30 | Χρήστες: 6
    KPIs: Throughput=162.44 Mbps, Latency=49.09 ms, Loss=6.13%, SINR=2.52 dB
    Εκτίμηση: Πτώση SINR (2.52 dB) με αυξημένο packet loss (6.13%) και latency (49.09 ms) παρά το χαμηλό/μέτριο φορτίο χρηστών.
    Προτεινόμενος έλεγχος: Έλεγχος για ραδιοπαρεμβολές (interference), σφάλμα κεραιών/RF ή προβλήματα ζεύξης.

[2] 2026-12-28 08:00 | Χρήστες: 63
    KPIs: Throughput=207.82 Mbps, Latency=38.8 ms, Loss=5.73%, SINR=19.24 dB
    Εκτίμηση: Αυξημένο packet loss (5.73%) χωρίς έντονη υποβάθμιση SINR (19.24 dB).
    Προτεινόμενος έλεγχος: Έλεγχος ραδιοκάλυψης/εμβέλειας, transport/backhaul ζεύξης ή απωλειών σε ενδιάμεσο κόμβο.

[3] 2026-12-28 11:30 | Χρήστες: 121
    KPIs: Throughput=125.44 Mbps, Latency=56.4 ms, Loss=7.43%, SINR=0.86 dB
    Εκτίμηση: Πτώση SINR (0.86 dB) με αυξημένο packet loss (7.43%) και latency (56.4 ms) παρά το χαμηλό/μέτριο φορτίο χρηστών.
    Προτεινόμενος έλεγχος: Έλεγχος για ραδιοπαρεμβολές (interference), σφάλμα κεραιών/RF ή προβλήματα ζεύξης.

[4] 2026-12-28 18:30 | Χρήστες: 77
    KPIs: Throughput=91.92 Mbps, Latency=47.77 ms, Loss=8.11%, SINR=-0.02 dB
    Εκτίμηση: Πτώση SINR (-0.02 dB) με αυξημένο packet loss (8.11%) και latency (47.77 ms) παρά το χαμηλό/μέτριο φορτίο χρηστών.
    Προτεινόμενος έλεγχος: Έλεγχος για ραδιοπαρεμβολές (interference), σφάλμα κεραιών/RF ή προβλήματα ζεύξης.

--- Σύγκριση με ετικέτα προσομοίωσης (is_anomaly) ---
Σωστές ανιχνεύσεις (TP): 4
Ψευδείς συναγερμοί (FP): 0
Χαμένες ανωμαλίες (FN): 0
```

## Τεχνικές Επιλογές & Επόμενα Βήματα

- **Γιατί Z-score χωρίς `is_anomaly`:** Αποφεύγει τη διαρροή ετικετών (data leakage) κατά την ανίχνευση και κρατά το `is_anomaly` αποκλειστικά για αξιολόγηση.
- **Επόμενες επεκτάσεις:** Σύγκριση με Isolation Forest ή κυλιόμενα baselines, πολυήμερη εποχικότητα (καθημερινές vs. Σαββατοκύριακο), CLI arguments (`argparse`) και unit tests για `validate_config()` / `diagnose_row()`.

## License / Copyright
Copyright (c) 2026 Christos Kalogiannidis. All rights reserved.
This repository is publicly viewable for portfolio purposes only.
No part of this code may be copied, modified, or redistributed without explicit written permission.
