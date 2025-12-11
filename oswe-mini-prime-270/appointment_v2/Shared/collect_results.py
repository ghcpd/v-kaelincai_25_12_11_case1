import xml.etree.ElementTree as ET, json, sys
root = ET.parse('results/results.xml').getroot()
# root might be <testsuites> with child <testsuite>
if root.tag == 'testsuites':
    tests = errors = failures = 0
    for ts in root.findall('testsuite'):
        tests += int(ts.attrib.get('tests', 0))
        errors += int(ts.attrib.get('errors', 0))
        failures += int(ts.attrib.get('failures', 0))
    metrics = {'tests': tests, 'errors': errors, 'failures': failures}
else:
    metrics = {'tests': int(root.attrib.get('tests',0)), 'errors': int(root.attrib.get('errors',0)), 'failures': int(root.attrib.get('failures',0))}
with open('results/results_post.json','w') as f:
    json.dump(metrics, f)
print(metrics)
