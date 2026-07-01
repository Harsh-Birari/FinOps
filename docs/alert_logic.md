# Alert Logic & State Machine Documentation

This document explains the warning and critical threshold calculations, database state configurations, and customization rules for the FinOps Free Tier Usage Tracker.

## Default Alert Rules

The tracker evaluates resource consumption and estimated charges against these default rules:

| Service / Metric | Monthly Limit | Warning Threshold (%) | Critical Threshold (%) | Unit | Justification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **EC2** | 750.0 | 70% (525 Hrs) | 90% (675 Hrs) | Hrs | 750 hours corresponds to 1 micro instance running 24/7. Exceeding this implies multiple instances are active. |
| **S3** | 5.0 | 80% (4.0 GB) | 95% (4.75 GB) | GB | standard storage capacity limit. |
| **Lambda** | 1,000,000 | 80% (800,000 reqs) | 90% (900,000 reqs) | Requests | Free requests limit per month. |
| **CloudWatch** | 10.0 | 75% (7.5 GB) | 90% (9.0 GB) | GB | CloudWatch log ingestion free limit. |
| **EBS** | 30.0 | 80% (24.0 GB) | 95% (28.5 GB) | GB-Mo | Cumulative EBS Volume sizes. |
| **RDS** | 750.0 | 70% (525 Hrs) | 90% (675 Hrs) | Hrs | Database micro instance run hours. |
| **DataTransfer**| 100.0 | 80% (80.0 GB) | 90% (90.0 GB) | GB | Data Transfer Out to Internet. |
| **Cost** | $0.00 | N/A (Trigger > $0) | Critical if > $0.00 | USD | Any cost > $0 triggers an immediate Critical alarm to maintain a $0 billing standard. |

---

## Alert State Machine Lifecycle

To avoid spamming warnings and logs, the system runs a basic state check before writing alerts:

```mermaid
stateDiagram-v2
    [*] --> Evaluator
    Evaluator --> AlertActive : Limit Exceeded
    Evaluator --> Safe : Under Threshold

    state AlertActive {
        [*] --> CheckDB
        CheckDB --> KeepStatus : Active alert already exists
        CheckDB --> InsertActive : No active alert exists
    }

    state Safe {
        [*] --> CheckActiveAlert
        CheckActiveAlert --> ResolveAlert : Active alert exists in DB
        CheckActiveAlert --> DoNothing : No active alert exists
    }

    ResolveAlert --> [*] : Status = RESOLVED
    InsertActive --> [*] : Status = ACTIVE
    KeepStatus --> [*]
    DoNothing --> [*]
```

1. **New Threshold Crossed**: If usage or estimated cost crosses the Warning/Critical threshold, the system checks for a record in the `alerts` table where `service = <service>`, `severity = <severity>`, and `status = 'ACTIVE'`.
2. **Alert Suppression**: If a matching active alert exists, the system suppresses the creation of duplicate database entries and log outputs.
3. **Severity Escapes**: If usage rises from a Warning to a Critical state, the system changes the status of the warning record to `RESOLVED` and inserts a new `ACTIVE` critical alert.
4. **Resolution Check**: If a subsequent resource check reveals that usage has returned to safe parameters (below thresholds), any active alerts for that service are updated in the database to `status = 'RESOLVED'`.

---

## Customizing Alert Thresholds

Threshold configuration is kept decoupled in [thresholds.json](file:///d:/devops/NEW_PROJECT_FILE/full project/internship-project/config/thresholds.json). You can edit parameters by modifying the JSON structure:

```json
  "EC2": {
    "limit": 750.0,
    "unit": "Hrs",
    "warning_pct": 70.0,
    "critical_pct": 90.0,
    "description": "EC2 t2.micro/t3.micro compute hours"
  }
```

- **limit**: Float representing the AWS Free Tier capacity.
- **warning_pct**: Float percentage at which a Warning alert is generated.
- **critical_pct**: Float percentage at which a Critical alert is generated.
- **description**: Internal shorthand label indicating the resource description in databases and reports.
