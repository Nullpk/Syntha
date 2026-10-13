# Intelligent Model Routing & Capability Registry

## 1. Overview
The Nexus Intelligent Model Router selects the optimal local or cloud intelligence for every incoming task. Decisions are calculated dynamically based on task requirements, hardware capacity, cost policies, and privacy constraints.

## 2. Hardware Capability Registry
The system interrogates host hardware using native OS APIs (`ctypes.windll.kernel32.GlobalMemoryStatusEx` on Windows, sysctl/procfs on Unix):
- CPU architecture and core count
- Total and available System RAM
- GPU architecture and available VRAM
- Disk storage capacity

## 3. Routing Policies
1. **`LOCAL_ONLY`:** Never offloads tasks to cloud providers. Ensures 100% offline privacy.
2. **`LOCAL_PREFERRED`:** Routes to local models first. Only escalates to cloud teachers if the local model fails verification or task complexity exceeds local capabilities.
3. **`COST_OPTIMIZED`:** Minimizes token spend by routing simple reasoning to local or high-efficiency models.
4. **`MAX_PERFORMANCE`:** Directly engages top-tier cloud models (Claude 3.5 Sonnet, GPT-4o) for high-stakes missions.

## 4. Cost Tracker & Autonomy Analytics
The system logs every token processed, estimating expenditure and reporting the local autonomy rate:
$$\text{Autonomy Rate} = \frac{\text{Local Tasks Executed}}{\text{Total Tasks Executed}} \times 100\%$$
