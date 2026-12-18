import yaml


def write_manifest(template, output, values, pull_secret=''):
    # populate the existing yaml template
    content = template.read_text()
    for key in values:
        content = content.replace(f'__{key}__', str(values[key]))

    if pull_secret:
        manifest = yaml.safe_load(content)
        if manifest['kind'] == 'Job':
            spec = manifest['spec']['template']['spec']
        else:
            spec = manifest['spec']
        spec['imagePullSecrets'] = [{'name': pull_secret}]
        content = yaml.safe_dump(manifest, sort_keys=False)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content)
