Command example:

python google_forms_filler.py --url "https://docs.google.com/forms/d/e/1FAIpQLSdy54TM3MjRyLMuGwumxrBAI5DzN0BkDtKNPPO0TZLeIwPzNw/viewform?usp=header" ^
  --submissions 10 --no-headless ^
  --nat-label "Your Nationality?" ^
  --brand-label "Which brand(s) do you currently use?" ^
  --checkbox-min 2 --checkbox-max 3 ^
  --between-min 600 --between-max 3600 ^
  --debug-checkbox --debug-text
