import argparse
import csv
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(description='График точек CSV без подключения к БД')
    parser.add_argument('file')
    parser.add_argument('--output')
    args = parser.parse_args()
    import matplotlib
    if args.output:
        matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    groups = defaultdict(list)
    with open(args.file, encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream):
            groups[(row['variable_name'], row['term_name'])].append((float(row['x']), float(row['mu'])))
    for label, points in groups.items():
        x, y = zip(*sorted(points))
        plt.plot(x, y, label=' / '.join(label))
    plt.xlabel('x')
    plt.ylabel('μ(x)')
    plt.legend()
    plt.grid(alpha=0.2)
    if args.output:
        plt.savefig(args.output)
    else:
        plt.show()


if __name__ == '__main__':
    main()
