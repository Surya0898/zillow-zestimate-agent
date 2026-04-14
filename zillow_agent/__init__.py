"""
zillow_agent
------------
Zillow Zestimate Agent — fetch the current Zestimate for any US property address.

Quick start:
    from zillow_agent import ZillowEstimateAgent

    agent = ZillowEstimateAgent()
    result = agent.get_zestimate("1401 Ivywood Dr, Springfield, IL 62704")
    print(result["formatted"])  # "$273,100"
"""

from .agent import ZillowEstimateAgent

__all__ = ["ZillowEstimateAgent"]
