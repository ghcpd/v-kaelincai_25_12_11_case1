import os, json, requests, time

def test_post_change_acceptance():
    # Verify that integration tests already passed by reading results file
    path = os.path.join(os.getcwd(), 'results', 'results_post.json')
    assert os.path.exists(path), 'results_post.json not created'
    with open(path) as f:
        data = json.load(f)
    assert data.get('failures', 0) == 0
    assert data.get('errors', 0) == 0
    assert data.get('tests', 0) >= 5

    # Check health endpoint
    r = requests.get('http://localhost:5002/api/appointments/this-should-not-exist')
    assert r.status_code in (404, 200, 500)  # basic check for service up
    # Observability: ensure results file contains expected test counts
    print('Post-change acceptance checks passed')
