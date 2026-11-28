import argparse
import json


def main():
    parser = argparse.ArgumentParser(description='График точек JSON без подключения к БД')
    parser.add_argument('file')
    parser.add_argument('--output')
    args = parser.parse_args()
    import matplotlib
    if args.output:
        matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with open(args.file, encoding='utf-8') as stream:
        terms = json.load(stream)
    for term in terms:
        x, y = zip(*sorted(term['points']))
        plt.plot(x, y, label=term['variable_name']+' / '+term['term_name'])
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
