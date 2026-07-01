# AWS API Workflow Documentation

This document explains the Cost Explorer (CE) and CloudWatch API interactions, payload configurations, and API safety/resiliency routines.

## Ingesting Cost & Usage: Cost Explorer API

Cost Explorer is a billing metadata API. Since CE has a rate-limiting throttle (and charges $0.01 per request), the dashboard optimizes performance by caching fetched records in SQLite and querying with precise parameters.

### 1. Cost & Usage Payload Structure
The `CostFetcher` and `UsageFetcher` invoke the boto3 client method `get_cost_and_usage()`.

```python
response = ce_client.get_cost_and_usage(
    TimePeriod={
        "Start": "YYYY-MM-DD",
        "End": "YYYY-MM-DD"
    },
    Granularity="DAILY",
    Metrics=["UnblendedCost", "UsageQuantity"],
    GroupBy=[
        {
            "Type": "DIMENSION",
            "Key": "SERVICE"
        }
    ]
)
```

#### Parameter Clarifications:
- **TimePeriod**: Start date is inclusive, End date is exclusive. To fetch today, the window is `[today, tomorrow]`.
- **Granularity**: We use `DAILY` for cost trend analysis, but `MONTHLY` or custom aggregation can be queried.
- **Metrics**:
  - `UnblendedCost`: The raw, undiscounted cash cost matching cash invoices. Excellent for highlighting active charges.
  - `UsageQuantity`: The raw capacity quantity consumed (e.g. Hrs of EC2, GB of storage). We use this to evaluate resource consumption against Free Tier thresholds.
- **GroupBy**: Filters data by Dimensions or Tags. Grouping by dimension `SERVICE` separates EC2, S3, RDS, etc.

---

## Forecasting Monthly Costs

To calculate if you are going to exceed the Free Tier budget by the end of the month, we forecast using `get_cost_forecast()`:

```python
response = ce_client.get_cost_forecast(
    TimePeriod={
        "Start": "YYYY-MM-DD", # Typically today
        "End": "YYYY-MM-DD"   # First day of the next month
    },
    Metric="UNBLENDED_COST",
    Granularity="MONTHLY"
)
```

### Forecast Fallback Extrapolation:
Because the AWS Forecast engine requires historical usage before generating calculations, brand-new or very low-activity accounts will raise a `DataUnavailableException`.
- **Handling**: The `CostFetcher` catches exceptions from `get_cost_forecast` and returns a fallback code `-1.0`.
- **Baseline Extrapolation**: The main loop catches this indicator and extrapolates cost using the daily rate:
  $$\text{Forecasted Bill} = \text{Total Month-to-Date Cost} + \left( \text{Average Daily Cost of Current Month} \times \text{Days Remaining} \right)$$
  This provides robust calculations even on fresh accounts.

---

## API Resiliency: Retry with Exponential Backoff

To prevent rate throttling (`RequestLimitExceeded`), all AWS client actions are decorated with `@retry_aws_call`.

```mermaid
sequenceDiagram
    participant App as Python Application
    participant Wrapper as Retry Decorator
    participant AWS as AWS Cost Explorer API

    App->>Wrapper: Call fetch_daily_costs()
    Wrapper->>AWS: Invoke API Request
    alt Success (200 OK)
        AWS-->>Wrapper: Returns payload JSON
        Wrapper-->>App: Return flat list
    else AWS Rate Throttled (400 RequestLimitExceeded)
        AWS-->>Wrapper: Error Exception
        Note over Wrapper: Calculate exponential delay:<br/>delay = base_delay * 2^attempt + jitter
        Wrapper->>Wrapper: Sleep(delay)
        Wrapper->>AWS: Re-invoke API Request (Attempt 2)
        AWS-->>Wrapper: Returns payload JSON
        Wrapper-->>App: Return flat list
    end
```

- **Base delay**: Starts at 1.5 seconds.
- **Backoff scale**: Multiplies delay by $2^{\text{retry\_count}}$ on successive failures.
- **Random Jitter**: Introduces random milliseconds (`random.uniform(0.1, 1.0)`) to spread retry attempts and prevent concurrent collisions.
