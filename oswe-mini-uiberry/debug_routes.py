from src.service import create_app

app = create_app()

for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    methods = ",".join(sorted(rule.methods))
    print(f"{rule.rule:30} -> {rule.endpoint:30} [{methods}]")
