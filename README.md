# Budget Analyzer 

A simple web app that takes a bank-transaction CSV and turns it into a dashboard so you can quickly see where your money is going.

**What it shows**
- Total income, total expenses, and number of transactions  
- Spending by category (groceries, bills, rent, etc.)
- Recurring/subscription-style charges with an estimated monthly cost
- Charts: category spending + daily expense trend

Built with **Flask + Pandas + Chart.js**.

---

## Run it locally

```bash
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Mac/Linux
# source .venv/bin/activate

pip install -r requirements.txt
python app.py

```
