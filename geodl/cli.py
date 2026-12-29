"""Command line interface, see geodl --help"""
import argparse
import json
import sys

from geodl.core.http import DownloadError
from geodl.sources import SOURCES, download

EDGES = ('west', 'south', 'east', 'north')


def build_parser():
    parser = argparse.ArgumentParser(prog='geodl', description='Download geospatial data for a bounding box')
    commands = parser.add_subparsers(dest='command', required=True)

    commands.add_parser('list', help='list the data sources')

    download_parser = commands.add_parser('download', help='download from one source')
    sources = download_parser.add_subparsers(dest='source', required=True, metavar='SOURCE')
    for name, source in SOURCES.items():
        source_parser = sources.add_parser(name, help=source.summary, description=source.summary)
        source_parser.add_argument('--bbox', nargs=4, type=float, required=True,
                                   metavar=tuple(edge.upper() for edge in EDGES), help='in degrees')
        source_parser.add_argument('--output-dir', default='output', help='default: output')
        for option, arguments in source.options.items():
            source_parser.add_argument('--' + option.replace('_', '-'), **arguments)

    run_parser = commands.add_parser('run', help='run a task of a JSON file')
    run_parser.add_argument('task', help='name of the task')
    run_parser.add_argument('--config', default='task_config.json', help='default: task_config.json')
    run_parser.add_argument('--output-dir', help='overrides the output_dir of the task')
    return parser


def load_task(config_path, task_name):
    """Read a task and return the arguments for geodl.download"""
    with open(config_path, encoding='utf-8') as f:
        config = json.load(f)
    tasks = config.get('tasks', {})
    if task_name not in tasks:
        raise ValueError(f"Task {task_name!r} not found in {config_path}, choose from {list(tasks)}")
    task = dict(tasks[task_name])
    missing = [key for key in ('source', *EDGES) if key not in task]
    if missing:
        raise ValueError(f"Task {task_name!r} lacks {', '.join(missing)}")
    task['bbox'] = tuple(task.pop(edge) for edge in EDGES)
    if 'default_api_key' in config and task['source'].startswith('opentopo'):
        task.setdefault('api_key', config['default_api_key'])
    return task


def main(argv=None):
    """Run the command line and return the exit code"""
    arguments = vars(build_parser().parse_args(argv))
    command = arguments.pop('command')
    if command == 'list':
        for name, source in SOURCES.items():
            print(f"{name:16} {source.summary}")
        return 0
    try:
        if command == 'run':
            task = load_task(arguments['config'], arguments['task'])
            if arguments['output_dir']:
                task['output_dir'] = arguments['output_dir']
            arguments = task
        paths = download(**arguments)
    except (DownloadError, ValueError, ImportError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(f"{len(paths)} files:")
    for path in paths:
        print(path)
    return 0
