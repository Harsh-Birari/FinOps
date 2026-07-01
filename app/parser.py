import logging
from typing import Dict, List, Any
from config import settings

logger = logging.getLogger("finops")

def parse_daily_costs(ce_response: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Parses Cost Explorer response for daily costs.
    Returns:
        List[Dict[str, Any]]: [{'date': 'YYYY-MM-DD', 'cost': float, 'currency': str}]
    """
    parsed = []
    results = ce_response.get("ResultsByTime", [])
    
    for r in results:
        date = r.get("TimePeriod", {}).get("Start")
        total = r.get("Total", {})
        cost_metric = total.get("UnblendedCost", {})
        
        cost = float(cost_metric.get("Amount", 0.0))
        currency = cost_metric.get("Unit", "USD")
        
        parsed.append({
            "date": date,
            "cost": cost,
            "currency": currency
        })
        
    return parsed


def parse_service_costs(ce_response: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Parses Cost Explorer response grouped by SERVICE.
    Returns:
        List[Dict[str, Any]]: [{'date': 'YYYY-MM-DD', 'service': str, 'cost': float, 'currency': str}]
    """
    parsed = []
    results = ce_response.get("ResultsByTime", [])
    
    for r in results:
        date = r.get("TimePeriod", {}).get("Start")
        groups = r.get("Groups", [])
        
        for g in groups:
            # Service Name is usually the first element in Keys
            raw_service = g.get("Keys", ["Unknown"])[0]
            # Normalize service name
            normalized_service = settings.SERVICE_NAME_MAP.get(raw_service, raw_service)
            
            metrics = g.get("Metrics", {})
            cost_metric = metrics.get("UnblendedCost", {})
            
            cost = float(cost_metric.get("Amount", 0.0))
            currency = cost_metric.get("Unit", "USD")
            
            # Skip if cost is zero to avoid cluttering DB (except if we want to track everything)
            if cost >= 0.0:
                parsed.append({
                    "date": date,
                    "service": normalized_service,
                    "cost": cost,
                    "currency": currency
                })
                
    return parsed


def parse_usage_history(ce_response: Dict[str, Any], thresholds: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Parses Cost Explorer response grouped by SERVICE to extract usage amounts and limits.
    Returns:
        List[Dict[str, Any]]: [{
            'date': 'YYYY-MM-DD', 'service': str, 'usage_type': str, 
            'usage_amount': float, 'usage_unit': str, 'limit_amount': float, 
            'usage_percentage': float
        }]
    """
    parsed = []
    results = ce_response.get("ResultsByTime", [])
    
    for r in results:
        date = r.get("TimePeriod", {}).get("Start")
        groups = r.get("Groups", [])
        
        # Keep track of usage by service to combine if necessary
        # Usually, each group is a service with its usage quantity
        for g in groups:
            raw_service = g.get("Keys", ["Unknown"])[0]
            normalized_service = settings.SERVICE_NAME_MAP.get(raw_service, raw_service)
            
            # We only track services that we have defined thresholds for
            if normalized_service not in thresholds:
                continue
                
            metrics = g.get("Metrics", {})
            usage_metric = metrics.get("UsageQuantity", {})
            
            usage_amount = float(usage_metric.get("Amount", 0.0))
            usage_unit = usage_metric.get("Unit", thresholds[normalized_service]["unit"])
            
            limit_amount = thresholds[normalized_service]["limit"]
            
            # Handle percentage calculation
            if limit_amount > 0:
                usage_percentage = (usage_amount / limit_amount) * 100.0
            else:
                usage_percentage = 0.0
                
            parsed.append({
                "date": date,
                "service": normalized_service,
                "usage_type": thresholds[normalized_service].get("description", "Usage Quantity"),
                "usage_amount": usage_amount,
                "usage_unit": usage_unit,
                "limit_amount": limit_amount,
                "usage_percentage": usage_percentage
            })
            
    return parsed
