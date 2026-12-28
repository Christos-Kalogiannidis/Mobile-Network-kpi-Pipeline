import csv
from datetime import datetime, timedelta
import math
import random

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

# =====================================================================
# ΠΙΝΑΚΑΣ ΡΥΘΜΙΣΕΩΝ ΧΡΗΣΤΗ (USER CONFIGURATION)
# Αλλάζεις ΜΟΝΟ τις τιμές εδώ για να προσαρμόσεις την προσομοίωση
# σε διαφορετική περιοχή (π.χ. αστικό κέντρο, τουριστική ζώνη, γραφεία).
# =====================================================================

# --- 1. Χρονικό παράθυρο & δειγματοληψία ---
START_TIMESTAMP = (
    "2026-12-28 00:00"  # Ημερομηνία/ώρα έναρξης ("YYYY-MM-DD HH:MM")
)
NUM_DAYS = (
    1  # Διάρκεια προσομοίωσης σε ημέρες (>= 1). Μεγαλύτερη τιμή = μεγαλύτερο
       # δείγμα
)
INTERVAL_MINUTES = (
    30  # Βήμα δειγματοληψίας σε λεπτά (π.χ. 15, 30, 60)
)
RANDOM_SEED = (
    None  # None για τυχαιότητα σε κάθε εκτέλεση, ή ακέραιος (π.χ. 42) για demo
)

# --- 2. Ώρες αιχμής περιοχής (Default: οι ζώνες που έχουμε ορίσει) ---
# Μορφή κάθε στοιχείου: (ωρα_εναρξης, ωρα_ληξης, συντελεστης_εντασης)
# - ωρα_εναρξης / ωρα_ληξης: ακέραιες ώρες 0..23 (με έμφαση στο προφίλ της περιοχής)
# - συντελεστης_εντασης: 0.0 έως 1.0+ (π.χ. 0.65 = μέτρια αιχμή, 1.00 = μέγιστη αιχμή)
PEAK_WINDOWS = [
    (11, 14, 0.65),  # Μεσημεριανή αιχμή (11:00 - 14:59)
    (19, 22, 1.00),  # Κύρια βραδινή αιχμή (19:00 - 22:59)
]

# --- 3. Προφίλ πληθυσμού / χρηστών κυψέλης ---
MIN_USERS = (
    10  # Κατώτατο όριο βάσης χρηστών (ακόμη και σε ώρες ελάχιστης κίνησης)
)
BASE_DAY_USERS = 55  # Κανονική ημερήσια βάση χρηστών εκτός αιχμής
PEAK_EXTRA_USERS = (
    155  # Επιπλέον χρήστες στο μέγιστο της αιχμής (συντελεστής 1.00)
)
USER_NOISE_STD = 10.0  # Τυπική απόκλιση τυχαίου θορύβου στους χρήστες

# --- 4. Πιθανότητα & σενάρια ανωμαλιών (ρεαλιστική προσομοίωση) ---
ANOMALY_PROB = (
    0.04  # Συνολική πιθανότητα εμφάνισης ανωμαλίας ανά δείγμα (0.04 = 4%)
)
ANOMALY_WEIGHTS = {
    "interference": (
        0.45  # Ραδιοπαρεμβολές / κακό SINR + loss + latency + πτώση throughput
    ),
    "congestion": (
        0.30  # Συμφόρηση / υψηλός φόρτος χρηστών με σχετικά σταθερό SINR
    ),
    "backhaul_link": (
        0.25  # Ζεύξη/κάλυψη/ουρές: αυξημένο loss & latency χωρίς κατάρρευση SINR
    ),
}

# --- 5. Ονόματα αρχείων εξόδου ---
CSV_OUTPUT = "cell_metrics.csv"
PLOT_OUTPUT = "cell_kpis_overview.png"
# =====================================================================


def validate_config() -> None:
  """Ελέγχει ότι οι ρυθμίσεις χρήστη είναι έγκυρες πριν ξεκινήσει η εκτέλεση."""
  datetime.strptime(START_TIMESTAMP, "%Y-%m-%d %H:%M")
  if NUM_DAYS < 1:
    raise ValueError("Το NUM_DAYS πρέπει να είναι τουλάχιστον 1.")
  if INTERVAL_MINUTES <= 0 or (24 * 60) % INTERVAL_MINUTES != 0:
    raise ValueError(
        "Το INTERVAL_MINUTES πρέπει να διαιρεί ακριβώς το 24ωρο (π.χ. 15, 30,"
        " 60)."
    )
  if RANDOM_SEED is not None and not isinstance(RANDOM_SEED, int):
    raise ValueError("Το RANDOM_SEED πρέπει να είναι None ή ακέραιος.")
  if not (0.0 <= ANOMALY_PROB <= 1.0):
    raise ValueError(
        "Το ANOMALY_PROB πρέπει να βρίσκεται στο διάστημα [0.0, 1.0]."
    )
  for start_h, end_h, weight in PEAK_WINDOWS:
    if not (0 <= start_h <= 23 and 0 <= end_h <= 23):
      raise ValueError("Οι ώρες αιχμής πρέπει να είναι στο διάστημα 0..23.")
    if start_h > end_h:
      raise ValueError(
          "Σε κάθε ζώνη αιχμής η ώρα έναρξης πρέπει να είναι <= ώρας λήξης."
      )
    if weight < 0:
      raise ValueError(
          "Ο συντελεστής έντασης αιχμής δεν μπορεί να είναι αρνητικός."
      )


def peak_factor(exact_hour: float) -> float:
  """Επιστρέφει ομαλή ένταση αιχμής [0.0, ...] με βάση τις PEAK_WINDOWS."""
  factor = 0.0
  for start_h, end_h, weight in PEAK_WINDOWS:
    center = (start_h + end_h + 1) / 2.0
    half_span = max(1.0, ((end_h - start_h + 1) / 2.0) + 1.0)
    dist = abs(exact_hour - center)
    if dist < half_span:
      smooth = 0.5 * (1.0 + math.cos((dist / half_span) * math.pi))
      factor = max(factor, smooth * weight)
  return factor


def choose_anomaly_scenario(connected_users: int) -> str:
  """Επιλέγει σενάριο ανωμαλίας με πιθανότητες, προσαρμοσμένες στο φορτίο."""
  w_inter = ANOMALY_WEIGHTS["interference"]
  w_cong = ANOMALY_WEIGHTS["congestion"] * (
      1.35 if connected_users >= 130 else 0.70
  )
  w_link = ANOMALY_WEIGHTS["backhaul_link"]

  total = w_inter + w_cong + w_link
  if total <= 0:
    return "interference"
  r = random.random() * total
  if r < w_inter:
    return "interference"
  if r < w_inter + w_cong:
    return "congestion"
  return "backhaul_link"


def generate_dataset(output_csv: str) -> pd.DataFrame:
  """Παράγει τη χρονοσειρά KPIs κυψέλης και την αποθηκεύει σε CSV."""
  if RANDOM_SEED is not None:
    random.seed(RANDOM_SEED)

  start_time = datetime.strptime(START_TIMESTAMP, "%Y-%m-%d %H:%M")
  total_steps = (NUM_DAYS * 24 * 60) // INTERVAL_MINUTES
  rows = []

  for step in range(total_steps):
    current_time = start_time + timedelta(minutes=step * INTERVAL_MINUTES)
    exact_hour = current_time.hour + (current_time.minute / 60.0)

    night_dip = 0.35 if (2.0 <= exact_hour <= 6.5) else 1.0
    p_factor = peak_factor(exact_hour)

    expected_users = (
        MIN_USERS
        + (BASE_DAY_USERS * night_dip)
        + (PEAK_EXTRA_USERS * p_factor)
    )
    connected_users = max(
        3, int(round(expected_users + random.gauss(0, USER_NOISE_STD)))
    )

    sinr_db = round(
        max(
            -2.0,
            min(26.0, 22.0 - (connected_users * 0.022) + random.gauss(0, 1.8)),
        ),
        2,
    )

    loss_from_sinr = max(0.0, (10.0 - sinr_db) * 0.035)
    packet_loss_pct = round(
        max(
            0.0,
            0.05
            + (connected_users * 0.0008)
            + loss_from_sinr
            + random.gauss(0, 0.06),
        ),
        2,
    )

    latency_ms = round(
        max(
            8.0,
            10.5
            + (connected_users * 0.07)
            + (packet_loss_pct * 4.5)
            + random.gauss(0, 1.8),
        ),
        2,
    )

    load_factor = max(0.25, 1.0 - (connected_users / 340.0))
    loss_penalty = max(0.35, 1.0 - (packet_loss_pct * 0.08))
    throughput_mbps = round(
        max(10.0, (440.0 * load_factor * loss_penalty) + random.gauss(0, 14.0)),
        2,
    )

    is_anomaly = 0
    if random.random() < ANOMALY_PROB:
      is_anomaly = 1
      scenario = choose_anomaly_scenario(connected_users)

      if scenario == "interference":
        sinr_db = round(random.uniform(-3.0, 3.5), 2)
        packet_loss_pct = round(random.uniform(3.2, 8.5), 2)
        latency_ms = round(latency_ms * random.uniform(2.0, 3.5) + 12.0, 2)
        throughput_mbps = round(
            max(8.0, throughput_mbps * random.uniform(0.25, 0.50)), 2
        )
      elif scenario == "congestion":
        connected_users = max(
            connected_users + random.randint(25, 65),
            random.randint(135, 250),
        )
        sinr_db = round(
            max(6.0, min(22.0, sinr_db - random.uniform(0.5, 3.0))), 2
        )
        packet_loss_pct = round(
            max(packet_loss_pct, random.uniform(0.6, 2.2)), 2
        )
        latency_ms = round(latency_ms * random.uniform(1.8, 2.8) + 8.0, 2)
        throughput_mbps = round(
            max(12.0, throughput_mbps * random.uniform(0.30, 0.55)), 2
        )
      else:
        sinr_db = round(
            max(8.0, min(23.0, sinr_db + random.uniform(-2.0, 1.5))), 2
        )
        packet_loss_pct = round(random.uniform(2.8, 7.5), 2)
        latency_ms = round(latency_ms * random.uniform(1.9, 3.2) + 10.0, 2)
        throughput_mbps = round(
            max(10.0, throughput_mbps * random.uniform(0.40, 0.68)), 2
        )

    rows.append([
        current_time.strftime("%Y-%m-%d %H:%M"),
        connected_users,
        throughput_mbps,
        latency_ms,
        packet_loss_pct,
        sinr_db,
        is_anomaly,
    ])

  headers = [
      "timestamp",
      "connected_users",
      "throughput_mbps",
      "latency_ms",
      "packet_loss_pct",
      "sinr_db",
      "is_anomaly",
  ]

  with open(output_csv, mode="w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(headers)
    writer.writerows(rows)

  return pd.read_csv(output_csv)


def diagnose_row(row: pd.Series) -> tuple[str, str]:
  """Συνθέτει ενδεικτική εκτίμηση κατάστασης και πρώτο βήμα ελέγχου."""
  low_sinr = row["sinr_db_z_low"] > 2.2 or row["sinr_db"] < 2.0
  high_loss = row["packet_loss_pct_z"] > 2.2 or row["packet_loss_pct"] > 2.5
  high_latency = row["latency_ms_z"] > 2.2 or row["latency_ms"] > 50.0
  low_tput = row["throughput_mbps_z_low"] > 2.0
  # Σταθερό κατώφλι υψηλού φορτίου για το τρέχον προφίλ κυψέλης (μελλοντικά
  # μπορεί να γίνει δυναμικό με βάση το BASE_DAY_USERS / PEAK_EXTRA_USERS).
  high_load = row["connected_users"] >= 130

  if low_sinr and (high_loss or high_latency):
    load_note = (
        "σε συνθήκες υψηλού φορτίου"
        if high_load
        else "παρά το χαμηλό/μέτριο φορτίο χρηστών"
    )
    diagnosis = (
        f"Πτώση SINR ({row['sinr_db']} dB) με αυξημένο packet loss"
        f" ({row['packet_loss_pct']}%) και latency ({row['latency_ms']} ms)"
        f" {load_note}."
    )
    action = (
        "Έλεγχος για ραδιοπαρεμβολές (interference), σφάλμα κεραιών/RF ή"
        " προβλήματα ζεύξης."
    )
  elif high_load and (low_tput or high_latency) and not low_sinr:
    diagnosis = (
        f"Αυξημένος φόρτος χρηστών ({row['connected_users']}) με πτώση"
        f" throughput ({row['throughput_mbps']} Mbps) ή αυξημένο latency"
        f" ({row['latency_ms']} ms) χωρίς έντονη πτώση SINR."
    )
    action = (
        "Έλεγχος χωρητικότητας κελιού, κατανομής πόρων ή load balancing προς"
        " γειτονικά κελιά."
    )
  elif high_loss and not low_sinr:
    diagnosis = (
        f"Αυξημένο packet loss ({row['packet_loss_pct']}%) χωρίς έντονη"
        f" υποβάθμιση SINR ({row['sinr_db']} dB)."
    )
    action = (
        "Έλεγχος ραδιοκάλυψης/εμβέλειας, transport/backhaul ζεύξης ή απωλειών"
        " σε ενδιάμεσο κόμβο."
    )
  elif high_latency or low_tput:
    diagnosis = (
        f"Απόκλιση απόδοσης (Throughput: {row['throughput_mbps']} Mbps,"
        f" Latency: {row['latency_ms']} ms) με {row['connected_users']}"
        " χρήστες."
    )
    action = (
        "Έλεγχος καθυστερήσεων στη ζεύξη/κορμό και τοπικών logs του σταθμού"
        " βάσης."
    )
  else:
    diagnosis = "Τοπική απόκλιση KPIs που απαιτεί στοχευμένη επαλήθευση."
    action = "Σύγκριση με προηγούμενα διαστήματα και έλεγχος μετρήσεων κελιού."

  return diagnosis, action


def analyze_anomalies(df: pd.DataFrame) -> None:
  """Εντοπίζει αποκλίσεις μέσω Z-score χωρίς χρήση της στήλης is_anomaly."""
  work_df = df.copy()

  for col in ["latency_ms", "packet_loss_pct"]:
    mean_val = work_df[col].mean()
    std_val = work_df[col].std()
    work_df[f"{col}_z"] = (
        (work_df[col] - mean_val) / std_val if std_val > 0 else 0.0
    )

  for col in ["sinr_db", "throughput_mbps"]:
    mean_val = work_df[col].mean()
    std_val = work_df[col].std()
    work_df[f"{col}_z_low"] = (
        (mean_val - work_df[col]) / std_val if std_val > 0 else 0.0
    )

  work_df["detected_anomaly"] = (
      (work_df["latency_ms_z"] > 2.2)
      | (work_df["packet_loss_pct_z"] > 2.2)
      | (work_df["sinr_db_z_low"] > 2.2)
      | (
          (work_df["throughput_mbps_z_low"] > 2.0)
          & (work_df["latency_ms_z"] > 1.5)
      )
  ).astype(int)

  detected = work_df[work_df["detected_anomaly"] == 1]

  print("\n=== ΑΝΑΦΟΡΑ ΑΝΙΧΝΕΥΣΗΣ & ΔΙΑΓΝΩΣΗΣ (ΧΩΡΙΣ is_anomaly) ===")
  print(f"Σύνολο δειγμάτων: {len(work_df)}")
  print(f"Εντοπισμένες ανωμαλίες: {len(detected)}\n")

  if detected.empty:
    print("Δεν εντοπίστηκαν ανωμαλίες με τα τρέχοντα κατώφλια Z-score.\n")
  else:
    for idx, (_, row) in enumerate(detected.iterrows(), start=1):
      diagnosis, action = diagnose_row(row)
      print(f"[{idx}] {row['timestamp']} | Χρήστες: {row['connected_users']}")
      print(
          f"    KPIs: Throughput={row['throughput_mbps']} Mbps,"
          f" Latency={row['latency_ms']} ms, Loss={row['packet_loss_pct']}%,"
          f" SINR={row['sinr_db']} dB"
      )
      print(f"    Εκτίμηση: {diagnosis}")
      print(f"    Προτεινόμενος έλεγχος: {action}\n")

  true_pos = (
      (work_df["detected_anomaly"] == 1) & (work_df["is_anomaly"] == 1)
  ).sum()
  false_pos = (
      (work_df["detected_anomaly"] == 1) & (work_df["is_anomaly"] == 0)
  ).sum()
  false_neg = (
      (work_df["detected_anomaly"] == 0) & (work_df["is_anomaly"] == 1)
  ).sum()

  print("--- Σύγκριση με ετικέτα προσομοίωσης (is_anomaly) ---")
  print(f"Σωστές ανιχνεύσεις (TP): {true_pos}")
  print(f"Ψευδείς συναγερμοί (FP): {false_pos}")
  print(f"Χαμένες ανωμαλίες (FN): {false_neg}")


def plot_kpis(df: pd.DataFrame, output_png: str) -> None:
  """Δημιουργεί διάγραμμα KPIs τριών ζωνών και το αποθηκεύει σε PNG."""
  plot_df = df.copy()
  plot_df["timestamp"] = pd.to_datetime(plot_df["timestamp"])

  fig, axes = plt.subplots(3, 1, figsize=(12, 9), sharex=True)
  fig.suptitle(
      "Mobile Cell KPIs Overview (Simulation)", fontsize=14, fontweight="bold"
  )

  ax1_twin = axes[0].twinx()
  (l1,) = axes[0].plot(
      plot_df["timestamp"],
      plot_df["connected_users"],
      color="tab:blue",
      label="Connected Users",
  )
  (l2,) = ax1_twin.plot(
      plot_df["timestamp"],
      plot_df["throughput_mbps"],
      color="tab:green",
      linestyle="--",
      label="Throughput (Mbps)",
  )
  axes[0].set_ylabel("Users", color="tab:blue")
  ax1_twin.set_ylabel("Throughput (Mbps)", color="tab:green")
  axes[0].set_title("Traffic Load vs. Throughput")
  axes[0].grid(True, alpha=0.3)
  axes[0].legend([l1, l2], [l1.get_label(), l2.get_label()], loc="upper left")

  axes[1].plot(
      plot_df["timestamp"],
      plot_df["latency_ms"],
      color="tab:orange",
      label="Latency (ms)",
  )
  axes[1].set_ylabel("Latency (ms)")
  axes[1].set_title("Round-Trip / Access Latency")
  axes[1].grid(True, alpha=0.3)
  axes[1].legend(loc="upper left")

  ax3_twin = axes[2].twinx()
  (l3,) = axes[2].plot(
      plot_df["timestamp"],
      plot_df["packet_loss_pct"],
      color="tab:red",
      label="Packet Loss (%)",
  )
  (l4,) = ax3_twin.plot(
      plot_df["timestamp"],
      plot_df["sinr_db"],
      color="tab:purple",
      linestyle=":",
      label="SINR (dB)",
  )
  axes[2].set_ylabel("Packet Loss (%)", color="tab:red")
  ax3_twin.set_ylabel("SINR (dB)", color="tab:purple")
  axes[2].set_xlabel("Time (HH:MM)")
  axes[2].set_title("Packet Loss & Radio Signal Quality (SINR)")
  axes[2].grid(True, alpha=0.3)
  axes[2].legend([l3, l4], [l3.get_label(), l4.get_label()], loc="upper left")

  locator = mdates.AutoDateLocator(minticks=6, maxticks=12)
  axes[2].xaxis.set_major_locator(locator)
  axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))

  start_str = plot_df["timestamp"].min().strftime("%Y-%m-%d %H:%M")
  end_str = plot_df["timestamp"].max().strftime("%Y-%m-%d %H:%M")
  days_label = "ημέρα" if NUM_DAYS == 1 else "ημέρες"
  fig.text(
      0.5,
      0.01,
      (
          f"Περίοδος: {start_str} έως {end_str} ({NUM_DAYS} {days_label}) |"
          f" Βήμα: {INTERVAL_MINUTES} λεπτά"
      ),
      ha="center",
      fontsize=10,
      style="italic",
  )

  plt.xticks(rotation=30)
  plt.tight_layout(rect=[0, 0.03, 1, 0.96])
  plt.savefig(output_png, dpi=150)
  plt.close(fig)
  print(f"\nΑποθηκεύτηκε το γράφημα στο '{output_png}'.")


def main() -> None:
  validate_config()
  df = generate_dataset(CSV_OUTPUT)
  unit_label = "ημέρα" if NUM_DAYS == 1 else "ημέρες"
  print(
      f"Παράχθηκαν {len(df)} εγγραφές ({NUM_DAYS} {unit_label}) και"
      f" αποθηκεύτηκαν στο '{CSV_OUTPUT}'."
  )
  analyze_anomalies(df)
  plot_kpis(df, PLOT_OUTPUT)


if __name__ == "__main__":
  main()