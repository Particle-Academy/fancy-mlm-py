<?php

declare(strict_types=1);

/**
 * Writes tests/fixtures/php-reference.json by RUNNING particle-academy/fancy-mlm.
 *
 *     php scripts/generate_fixtures.php ../fancy-mlm-php
 *
 * The expected side of every row is the PHP package's own answer. Nothing here is
 * computed by the Python port. Same PHP commit, same file: the random networks
 * and scenarios come from fixed seeds.
 *
 * Floats are written as the 16 hex digits of their IEEE 754 bits, so the
 * comparison is exact and INF survives JSON.
 */

use FancyMlm\Attribution\ArrayAttributionStore;
use FancyMlm\Attribution\AttributionPolicy;
use FancyMlm\Attribution\Exceptions\AttributionException;
use FancyMlm\Attribution\Exceptions\InvalidInput;
use FancyMlm\Attribution\ReferralCode;
use FancyMlm\Attribution\ReferralCodes;
use FancyMlm\Attribution\ReferralProgram;
use FancyMlm\Attribution\Scan;
use FancyMlm\Attribution\Scope;
use FancyMlm\Attribution\SessionHasher;
use FancyMlm\Attribution\SponsorCorrection;
use FancyMlm\Attribution\StatRow;
use FancyMlm\Contracts\MemberRepository;
use FancyMlm\Contracts\RewardSink;
use FancyMlm\Member;
use FancyMlm\Plan\CompensationPlan;
use FancyMlm\Referral\ReferralEngine;
use FancyMlm\Referral\RewardComputation;
use FancyMlm\Tree\TreeFactory;

$source = $argv[1] ?? null;
if ($source === null || ! is_file("$source/vendor/autoload.php")) {
    fwrite(STDERR, "usage: php scripts/generate_fixtures.php <fancy-mlm-php checkout with vendor/>\n");
    exit(2);
}
require "$source/vendor/autoload.php";
date_default_timezone_set('UTC');
ini_set('precision', '14');
ini_set('serialize_precision', '-1');
error_reporting(E_ALL & ~E_WARNING);

final class Members implements MemberRepository
{
    /** @var array<string,Member> */
    public array $byId = [];

    public function find(string $id): ?Member
    {
        return $this->byId[$id] ?? null;
    }
}

final class Paid implements RewardSink
{
    /** @var list<RewardComputation> */
    public array $paid = [];

    public function pay(RewardComputation $reward): void
    {
        $this->paid[] = $reward;
    }
}

function bits(float $value): string
{
    return is_nan($value) ? 'nan' : bin2hex(pack('E', $value));
}

/** The answer, or what was refused and with which words. */
function attempt(callable $fn): array
{
    try {
        return ['value' => $fn()];
    } catch (InvalidInput $e) {
        return ['error' => 'InvalidInput', 'field' => $e->field, 'message' => $e->getMessage()];
    } catch (AttributionException $e) {
        return ['error' => (new ReflectionClass($e))->getShortName(), 'message' => $e->getMessage()];
    }
}

function pickOne(array $from): mixed
{
    return $from[mt_rand(0, count($from) - 1)];
}

// --- plans -----------------------------------------------------------------

// Plan JSON is kept as TEXT: `1` and `1.0` are different inputs.
$plans = [
    '{}',
    '{"metric":"referral-bonus","levelFactors":[1.0,0.5,0.25],"tiers":{"default":1.0,"silver":1.25,"gold":1.5},"compression":true,"defaultTier":"default","tree":"unilevel","width":0}',
    '{"metric":"pts","levelFactors":[1,0.5],"tiers":{"gold":1.5,"silver":{"multiplier":1.25,"label":"Silver"}},"compression":false,"defaultTier":"base"}',
    '{"levelFactors":[1],"tiers":{"gold":2,"default":1.1}}',
    '{"levelFactors":[1],"tiers":{"gold":2}}',
    '{"tree":"binary","levelFactors":[0.1,0.2,0.3]}',
    '{"tree":"matrix","width":5,"levelFactors":[1]}',
    '{"tree":"matrix"}',
    '{"metric":null,"levelFactors":null,"tiers":null,"compression":null,"defaultTier":null,"tree":null,"width":null}',
];
$fields = [
    'metric' => ['""', '"0"', '0', '1', '1.0', '1.5', '-0.0', 'true', 'false', '1e15', '1e14', '123456789012345678901234', '0.1', '0.30000000000000004', '"  x  "', '"ünï"'],
    'levelFactors' => [
        '[]', '[0]', '[null]', '[null,1]', '[true,false]', '["0.5","1.5x","abc",""," 2","1e1",".5","-.5e-1","0x1A","1_000","+3","--3","1e400","-1e400","٣"]',
        '[[],[1],{},{"a":1}]', '[-1,-0.5]', '[1e308,1e308]', '[1e400]', '0.5', '"0.5"', 'true', 'false', '""', '{"a":1,"b":0.5}', '{"1":0.5,"0":1}',
        '[0.1,0.2,0.3,0.7,1.1,2.2]', '[123456789012345678901234]', '[5e-324]', '["\n0.25"]', '["\u000b0.25","\f0.5"," 0.75"]', '[1,1,1,1,1,1,1,1,1,1]',
    ],
    'tiers' => [
        '[]', '{}', '[1.5,2]', '{"0":1.5,"1":2}', '{"2":1.5,"1":2,"b":3,"0":4}', '{"01":1.5}', '{"-5":2,"5.0":3}', '{"":2}', '3', '"2.5"', '"x"', 'true', 'false',
        '{"gold":null}', '{"gold":"1.5"}', '{"gold":"x"}', '{"gold":true}', '{"gold":[]}', '{"gold":{}}', '{"gold":{"multiplier":null,"label":null}}',
        '{"gold":{"multiplier":"1.25","label":7}}', '{"gold":{"multiplier":0,"label":""}}', '{"gold":{"label":1.0}}', '{"gold":{"label":true}}', '{"gold":{"label":false}}',
        '{"gold":[2,3]}', '{"gold":{"multiplier":[]}}', '{"gold":{"multiplier":[9]}}', '{"gold":-1.5}', '{"default":0}', '{"default":{"multiplier":0.1}}',
        '{"constructor":2,"__proto__":3,"toString":4}', '{"gold":1e400}', '{"Gold":2,"gold":3}', '{"gold":123456789012345678901234}', '{"b":2,"a":1}',
    ],
    'compression' => ['true', 'false', '0', '1', '"0"', '"1"', '""', '"false"', '"0.0"', '0.0', '-0.0', '[]', '[0]', '{}', '" "', '"00"'],
    'defaultTier' => ['"gold"', '""', '"missing"', '0', '1.0', 'true', 'false'],
    'tree' => ['"unilevel"', '"binary"', '"matrix"', '"Binary"', '"matrix "', '""', '"ternary"', '0', '2.5', 'true', 'false'],
    'width' => ['0', '1', '2', '3', '7', '-1', '4.9', '-4.9', '"4"', '"4.9"', '" 5"', '"5x"', '"x"', '""', '"1e2"', 'true', 'false', '[]', '[9]', '1e19', '-1e19', '1e400', '9223372036854775807', '9223372036854775808', '"9223372036854775808"', '"-99999999999999999999"', '"1e30"', '"1e400"'],
];
foreach ($fields as $field => $values) {
    foreach ($values as $value) {
        $plans[] = "{\"$field\":$value}";
    }
}
foreach ($fields['width'] as $value) {
    $plans[] = "{\"tree\":\"matrix\",\"width\":$value}";
}
foreach (['"gold"', '0', '1.0', 'true', '""'] as $value) {
    $plans[] = "{\"defaultTier\":$value,\"tiers\":{\"gold\":2,\"0\":3,\"1\":4,\"\":5}}";
}

$tierKeys = ['default', 'gold', 'Gold', '', '0', '1', '01', '-5', '5.0', 'constructor', '__proto__', 'toString', 'a', 'missing'];
$planRows = [];
foreach ($plans as $json) {
    $plan = CompensationPlan::fromArray(json_decode($json, true, 512, JSON_THROW_ON_ERROR));
    $array = $plan->toArray();
    $tiers = [];
    foreach ($array['tiers'] as $key => $tier) {
        $tiers[] = [(string) $key, bits($tier['multiplier']), $tier['label']];
    }
    $factors = [];
    for ($level = -1; $level <= count($plan->levelFactors) + 1; $level++) {
        $factors[] = [$level, bits($plan->levelFactor($level))];
    }
    $planRows[] = [
        'plan' => $json,
        'expected' => [
            'keys' => array_keys($array),
            'metric' => $plan->metric,
            'levelFactors' => array_map(bits(...), $array['levelFactors']),
            'tiers' => $tiers,
            'compression' => $plan->compression,
            'defaultTier' => $plan->defaultTier,
            'tree' => $plan->tree,
            'width' => $plan->width,
            'levels' => $plan->levels(),
            'levelFactor' => $factors,
            'tierMultiplier' => array_map(static fn (string $k): array => [$k, bits($plan->tierMultiplier($k))], $tierKeys),
            'treeKey' => TreeFactory::for($plan)->key(),
            'frontlineCap' => TreeFactory::for($plan)->frontlineCap($plan),
        ],
    ];
}

// --- rounding --------------------------------------------------------------

$amounts = [0.0, 0.4, 0.5, 0.6, 0.49999999999999994, 0.5000000000000001, 1.4999999999999998, 2.4999999999999996,
    0.285 * 100, 1.005 * 100, 5.055 * 100, 1.255 * 1000, 19.99 * 100, 0.1 + 0.2, 1.15 * 10, 4503599627370495.5, 4503599627370496.5,
    4503599627370497.0, 9007199254740991.0, 9007199254740993.0, 9.2e18, 9.3e18, 1e19, 1.8446744073709552e19, 3.7e19, 1e25, 1e300,
    9223372036854774784.0, 9223372036854775808.0, 9223372036854777856.0, 5e-324, INF, NAN, 1e15 + 0.5, 1e14 + 0.5, 999999999999999.5, 99999.99999999999];
for ($i = 1; $i < 60; $i++) {
    $amounts[] = $i + 0.5;
}
mt_srand(20261221);
for ($i = 0; $i < 200; $i++) {
    $whole = mt_rand(0, 10 ** mt_rand(1, 9));
    $amounts[] = pickOne([$whole + 0.5, $whole / 100, $whole * 1.005, $whole / 7, $whole * 0.1 * 1.5, $whole + 0.5 - 1e-9]);
}
// null: the PHP package refuses an amount that does not fit an integer.
$asInt = static function (RewardComputation $reward): ?int {
    try {
        return $reward->amountAsInt();
    } catch (RangeException) {
        return null;
    }
};
$rounding = [];
foreach ($amounts as $amount) {
    foreach ([(float) $amount, -$amount] as $signed) {
        $reward = new RewardComputation('o', 'r', 1, 'm', 1.0, 'default', 1.0, 1.0, $signed);
        $rounding[] = [bits($signed), $asInt($reward)];
    }
}

// --- rewards over random networks ------------------------------------------

$pool = [
    '{"levelFactors":[1.0,0.5,0.25],"tiers":{"default":1.0,"silver":1.25,"gold":1.5}}',
    '{"levelFactors":[1.0,0.5,0.25],"tiers":{"default":1.0,"silver":1.25,"gold":1.5},"compression":false}',
    '{"levelFactors":[0.1,0.07,0.03,0.015,0.01],"tiers":{"default":1.1,"silver":1.3,"gold":0}}',
    '{"levelFactors":[0.1,0,0.05,-0.2,0.3],"tiers":{"silver":-1,"gold":{"multiplier":2.2,"label":"Gold"}},"metric":"pts"}',
    '{"levelFactors":[1,1,1,1,1,1,1,1,1,1,1,1],"tiers":{"default":0.333}}',
    '{"levelFactors":[]}',
    '{"levelFactors":[1e308,1e308],"tiers":{"gold":1e308}}',
];
$bases = [100.0, 99.99, 0.01, 19.99, 1.0, 3.33, 1e-300, 1e9 + 0.1, 0.0, -5.0, 5e-324, 1e308, NAN, INF, 33.3333333333];
$distribute = [];
for ($n = 0; $n < 420; $n++) {
    mt_srand(1000 + $n);
    $size = mt_rand(1, 14);
    $ids = [];
    for ($i = 0; $i < $size; $i++) {
        $ids[] = pickOne([(string) $i, "m$i"]);
    }
    $members = new Members();
    $spec = [];
    foreach ($ids as $i => $id) {
        // mostly a tree; sometimes a loop, a missing upline, an empty id or a self-reference
        $parent = static function () use ($ids, $i): ?string {
            $roll = mt_rand(0, 19);

            return match (true) {
                $roll === 0 => null,
                $roll === 1 => 'ghost',
                $roll === 2 => pickOne($ids),
                $roll === 3 => '',
                default => $i + 1 < count($ids) ? $ids[mt_rand($i + 1, min($i + 2, count($ids) - 1))] : null,
            };
        };
        $row = [$id, $parent(), pickOne(['default', 'silver', 'gold', 'none', '']), mt_rand(0, 3) > 0, mt_rand(0, 2) === 0 ? $parent() : null];
        $spec[] = $row;
        $members->byId[$id] = new Member($row[0], $row[1], $row[2], $row[3], $row[4]);
    }
    $data = json_decode(pickOne($pool), true);
    $data['tree'] = pickOne(['unilevel', 'binary', 'matrix']);
    $json = json_encode($data, JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR);
    $base = pickOne($bases);
    $origin = pickOne([$ids[0], $ids[0], $ids[0], pickOne($ids), 'ghost']);
    $context = pickOne([[], ['sale' => 7, 'note' => "caf\u{e9}"]]);
    $sink = new Paid();
    $rewards = (new ReferralEngine(CompensationPlan::fromArray(json_decode($json, true)), $members, $sink))->distribute($origin, $base, $context);
    $distribute[] = [
        'plan' => $json,
        'members' => $spec,
        'origin' => $origin,
        'base' => bits($base),
        'context' => (object) $context,
        'expected' => array_map(static function (RewardComputation $r) use ($asInt): array {
            $row = $r->toArray();
            foreach (['baseAmount', 'tierMultiplier', 'levelFactor', 'amount'] as $float) {
                $row[$float] = bits($row[$float]);
            }
            $row['context'] = (object) $row['context'];

            return [...$row, 'asInt' => $asInt($r)];
        }, $sink->paid),
    ];
    if (count($rewards) !== count($sink->paid)) {
        throw new LogicException('the sink and the return value differ');
    }
}

// --- text rules ------------------------------------------------------------

$long = str_repeat('a', 191);
$scopes = ['x', 'region-7', ' ', "\0", "a\nb", 'a:b', '0', $long, $long.'a', str_repeat('é', 95), str_repeat('é', 96), str_repeat("\u{1F600}", 47), str_repeat("\u{1F600}", 48), '',
    [], [''], ['a', ''], ['', 'a'], ['0'], ['a', 'b'], ['a:b'], ['a', 'b', 'c'], ['team:alpha', 'season 3'], ["!*'()~"], ['é'], ["\u{1F600}"], ["\0\n\r\t"],
    ['-_.~'], ['%41'], ['+ &=?#/\\"<>[]{}|^`$,;@'], [str_repeat('é', 31)], [str_repeat('é', 32)], [str_repeat('a', 95), str_repeat('b', 95)], [str_repeat('a', 95), str_repeat('b', 96)],
    [str_repeat(' ', 63)], [str_repeat(' ', 64)], ['a', 1], [null], [['a']], ["\u{7f}\u{80}"]];
foreach ([[1, 63], [64, 127]] as [$from, $to]) {
    $scopes[] = [implode('', array_map(chr(...), range($from, $to)))];
}

$codes = ['', ' ', 'abcdefgh2345', 'ABCDEFGH2345', 'abcdefgh234', str_repeat('z', 64), str_repeat('z', 65), " \t\n\r\0\x0Babcdefgh2345\x0B\0\r\n\t ", "\fabcdefgh2345", "\u{a0}abcdefgh2345",
    "abcdefgh2345\u{3000}", 'abcdefgh 2345', 'abcdefghi345', 'abcdefghl345', 'abcdefgho345', 'abcdefghu345', 'ABCDEFGHI345', "\u{212a}bcdefgh2345", "abcdefgh234\u{ff15}", "abcdefgh234\u{660}", 'abcdefgh-2345',
    'abcdefgh2345/../x', "abcdefgh\n2345", '000000000000', str_repeat(' ', 100).'abcdefgh2345', 'ÀBCDEFGH2345', "abcdefgh234\u{130}"];
foreach (range(0, 127) as $c) {
    $codes[] = 'abcdefgh234'.chr($c);
}

$texts = ['', ' ', "\t\n\r\0\x0B", 'x', '  x  ', "\u{a0}", "\u{a0}x\u{a0}", "\fx\f", "\u{3000}", "a\nb", '0', str_repeat('x', 1000), str_repeat('x', 1001), ' '.str_repeat('x', 1000).' ',
    str_repeat('é', 500), str_repeat('é', 500).'x', str_repeat("\u{1F600}", 250), str_repeat("\u{1F600}", 251), $long, $long.'a', ' '.$long, str_repeat('é', 95), str_repeat('é', 96), "\u{feff}x"];

$policies = ['{}', '{"model":"last_touch"}', '{"model":"first_touch","windowSeconds":86400,"dedupeSeconds":0}', '{"model":null,"windowSeconds":null,"dedupeSeconds":null}',
    '{"model":"LAST_TOUCH"}', '{"model":""}', '{"model":1.5}', '{"model":true}', '{"windowSeconds":0}', '{"windowSeconds":-1}', '{"windowSeconds":1}', '{"windowSeconds":0.9}', '{"windowSeconds":1.9}',
    '{"windowSeconds":"60"}', '{"windowSeconds":"60s"}', '{"windowSeconds":"x"}', '{"windowSeconds":true}', '{"windowSeconds":[]}', '{"windowSeconds":[1]}', '{"windowSeconds":1e400}', '{"windowSeconds":1e18}',
    '{"dedupeSeconds":-1}', '{"dedupeSeconds":-0.5}', '{"dedupeSeconds":"x"}', '{"dedupeSeconds":"-3"}', '{"dedupeSeconds":false}', '{"model":"bad","windowSeconds":0}', '{"windowSeconds":0,"dedupeSeconds":-1}'];

$sessions = [['k', 's'], ['k', ''], ['', 's'], ['', ''], ['é', '☃'], [str_repeat('k', 64), 's'], [str_repeat('k', 65), 's'], ["\0", "\0"], ['k', ' s '], ["k\n", "s\u{1F600}"], [str_repeat('é', 100), str_repeat('x', 10000)]];

$merges = [
    [[], []],
    [['b' => [1, 1], 'a' => [2, 1]], ['c' => 1, 'a' => 3]],
    [['10' => [3, 2], '9' => [1, 1], '1' => [5, 5]], ['2' => 1, '10' => 1]],
    [['Z' => [1, 1], 'a' => [1, 1], 'é' => [1, 1], "\u{ffff}" => [1, 1], "\u{1F600}" => [7, 3], '' => [1, 0]], ["\u{e000}" => 2]],
    [['01' => [1, 1], '1' => [1, 1], '1.0' => [1, 1], '1e0' => [1, 1], ' 1' => [1, 1]], []],
    [['x' => [7, 3]], ['x' => 10]],
];

$text = [
    'scope' => array_map(static fn ($s): array => [$s, attempt(static fn () => Scope::key($s))], $scopes),
    'code' => array_map(static fn (string $c): array => [$c, ReferralCodes::normalize($c)], $codes),
    'reason' => array_map(static fn (string $t): array => [$t, attempt(static fn () => SponsorCorrection::normalizeReason($t))], $texts),
    'actor' => array_map(static fn (string $t): array => [$t, attempt(static fn () => SponsorCorrection::assertActor($t))], $texts),
    'policy' => array_map(static fn (string $p): array => [$p, attempt(static function () use ($p): array {
        $policy = AttributionPolicy::fromArray(json_decode($p, true));

        return [$policy->model, $policy->windowSeconds, $policy->dedupeSeconds];
    })], $policies),
    'session' => array_map(static fn (array $s): array => [$s, attempt(static fn () => (new SessionHasher($s[0]))->hash($s[1]))], $sessions),
    'codeLength' => array_map(static fn (int $n): array => [$n, attempt(static fn () => strlen(ReferralCodes::generate($n)))], [-1, 0, 11, 12, 16, 64, 65]),
    'merge' => array_map(static function (array $m): array {
        $aggregates = array_map(static fn (array $a): array => ['scans' => $a[0], 'sessions' => $a[1]], $m[0]);
        $rows = array_map(
            static fn (StatRow $r): array => [...$r->toArray(), 'conversionRate' => bits($r->conversionRate)],
            StatRow::merge($aggregates, $m[1]),
        );

        return [[(object) $m[0], (object) $m[1]], $rows];
    }, $merges),
];

// --- whole programs --------------------------------------------------------

function when(DateTimeImmutable $at): string
{
    return $at->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.u');
}

function scanRow(?Scan $scan): ?array
{
    return $scan === null ? null : [$scan->id, $scan->code, $scan->memberId, $scan->scope, $scan->sessionHash, when($scan->scannedAt), (object) $scan->context];
}

function runStep(ReferralProgram $program, array $step): array
{
    return attempt(static function () use ($program, $step): mixed {
        switch ($step[0]) {
            case 'scan':
                $r = $program->recordScan($step[1], $step[2], (array) $step[3], new DateTimeImmutable($step[4]));

                return [$r->status, scanRow($r->scan)];
            case 'signup':
                return $program->attributeSignup($step[1], $step[2], new DateTimeImmutable($step[3]))->toArray();
            case 'assign':
                $program->assignSponsor($step[1], $step[2]);

                return null;
            case 'correct':
                $c = $program->correctSponsor($step[1], $step[2], $step[3], $step[4]);

                return [$c->id, $c->memberId, $c->fromSponsorId, $c->toSponsorId, $c->reason, $c->actorId, when($c->correctedAt)];
            case 'revoke':
                return $program->revokeCode($step[1]);
            case 'stats':
                return array_map(
                    static fn (StatRow $r): array => [...$r->toArray(), 'conversionRate' => bits($r->conversionRate)],
                    $program->stats($step[1], new DateTimeImmutable($step[2]), new DateTimeImmutable($step[3]), (array) $step[4]),
                );
            default:
                return $program->pruneScans($step[1], new DateTimeImmutable($step[2]));
        }
    });
}

function finish(ArrayAttributionStore $store, array $ids): array
{
    $end = ['scans' => $store->scanCount(), 'sponsors' => [], 'attributions' => [], 'corrections' => []];
    foreach ($ids as $id) {
        $end['sponsors'][] = [$id, $store->sponsorOf($id)];
        $a = $store->attributionFor($id);
        $end['attributions'][] = $a === null ? null : [$a->memberId, $a->sponsorMemberId, $a->code, $a->scope, $a->scanId, $a->model, when($a->attributedAt)];
        $end['corrections'][] = count($store->sponsorCorrections($id));
    }

    return $end;
}

$scenarios = [];
for ($n = 0; $n < 240; $n++) {
    mt_srand(9000 + $n);
    $ids = array_slice(['1', '2', '3', '10', 'é', 'z'], 0, mt_rand(2, 6));
    $policy = [
        'model' => pickOne(['first_touch', 'last_touch']),
        'windowSeconds' => pickOne([60, 3600, 86400, 2592000]),
        'dedupeSeconds' => pickOne([0, 1, 1800]),
    ];
    // times before 1970 round down, not toward zero
    $start = new DateTimeImmutable(mt_rand(0, 9) === 0 ? '1969-12-31T23:00:00Z' : '2026-11-04T00:00:00Z');
    $time = static fn (): string => $start->modify('+'.mt_rand(0, 7200).' seconds')->format('Y-m-d\TH:i:s').pickOne(['Z', '.500000Z', '.999999Z', '.000001Z', '+00:00']);
    $shifted = static fn (): string => (new DateTimeImmutable($time()))->setTimezone(new DateTimeZone(pickOne(['+05:30', '-08:00'])))->format('Y-m-d\TH:i:s.uP');

    $store = new ArrayAttributionStore();
    $seedMembers = [];
    foreach ($ids as $i => $id) {
        $sponsor = $i > 0 && mt_rand(0, 3) === 0 ? $ids[mt_rand(0, $i - 1)] : null;
        $store->addMember($id, $sponsor);
        $seedMembers[] = [$id, $sponsor];
    }
    $seedCodes = [];
    foreach (['a', 'b', 'c', 'd'] as $letter) {
        $row = [str_repeat($letter, 12), pickOne($ids), pickOne(['x', 'y', 'team%3A1:2']), pickOne(['active', 'active', 'active', 'revoked']), mt_rand(0, 3) === 0 ? $time() : null];
        $seedCodes[] = $row;
        $store->saveCode(new ReferralCode($row[0], $row[1], $row[2], $row[3], $row[4] === null ? null : new DateTimeImmutable($row[4])));
    }
    $clock = new DateTimeImmutable('2026-11-04T01:00:00Z');
    $allow = mt_rand(0, 3) > 0;
    $program = new ReferralProgram($store, new SessionHasher('fixture-key'), new AttributionPolicy(...array_values($policy)), static fn () => $clock, 16, static fn () => $allow);

    $steps = [];
    for ($s = 0; $s < 22; $s++) {
        $code = pickOne([str_repeat(pickOne(['a', 'b', 'c', 'd']), 12), strtoupper(str_repeat(pickOne(['a', 'b']), 12)).' ', 'e23456789012', 'nope']);
        $member = pickOne([...$ids, ...$ids, 'ghost']);
        $other = pickOne([...$ids, ...$ids, 'ghost']);
        $at = pickOne([$time(), $time(), $shifted()]);
        $session = pickOne(['s1', 's1', 's1', 's2', 's2', 's3', '']);
        $step = match (mt_rand(0, 11)) {
            0, 1, 2, 3 => ['scan', $code, $session, pickOne([(object) [], (object) ['campaign' => 'spring', 'n' => [1, 2.5, null]]]), $at],
            4, 5, 6 => ['signup', $member, $session, $at],
            7 => ['assign', $member, $other],
            8 => ['correct', $member, $other, pickOne(['ticket 1', ' ticket 2 ', '']), pickOne(['admin', 'admin', ' '])],
            9 => ['revoke', $code],
            10 => ['stats', pickOne(['code', 'scope', 'member', 'day']), $time(), $time(), (object) pickOne([[], ['member' => pickOne($ids)], ['scope' => 'x'], ['code' => str_repeat('a', 12)], ['member' => null], ['memberId' => '1']])],
            11 => ['prune', pickOne([1, 60, 3600, 86400, 2592000]), $time()],
        };
        $result = runStep($program, $step);
        $steps[] = ['step' => $step, 'expected' => $result];
    }
    $end = finish($store, $ids);
    $scenarios[] = ['policy' => $policy, 'members' => $seedMembers, 'codes' => $seedCodes, 'clock' => '2026-11-04T01:00:00Z', 'authorize' => $allow, 'steps' => $steps, 'end' => $end];
}

// Instants the random scenarios are unlikely to hit exactly.
$edges = [
    // before 1970 a fraction rounds DOWN: -1.5 s is second -2, so one second later is a new scan
    [1, 60, [['scan', 'aaaaaaaaaaaa', 's', '1969-12-31T23:59:58.500000Z'], ['scan', 'aaaaaaaaaaaa', 's', '1969-12-31T23:59:59Z'], ['scan', 'aaaaaaaaaaaa', 's', '1969-12-31T23:59:59.900000Z']]],
    // the window opens on a whole second even when the signup carries a fraction
    [0, 60, [['scan', 'aaaaaaaaaaaa', 's', '2026-11-04T00:00:00Z'], ['signup', '2', 's', '2026-11-04T00:01:00.500000Z']]],
    [0, 60, [['scan', 'aaaaaaaaaaaa', 's', '2026-11-03T23:59:59.999999Z'], ['signup', '2', 's', '2026-11-04T00:01:00.500000Z']]],
    // a scan later in the signup's own second has not happened yet
    [0, 60, [['scan', 'aaaaaaaaaaaa', 's', '2026-11-04T00:00:00.600000Z'], ['signup', '2', 's', '2026-11-04T00:00:00.500000Z']]],
    // retention keeps the scan exactly at the limit and deletes the one a microsecond older
    [0, 60, [['scan', 'aaaaaaaaaaaa', 's', '2026-11-04T00:00:00Z'], ['scan', 'aaaaaaaaaaaa', 't', '2026-11-03T23:59:59.999999Z'], ['prune', 60, '2026-11-04T00:01:00.700000Z']]],
    // [from, to): the first instant counts, the last does not
    [0, 60, [['scan', 'aaaaaaaaaaaa', 's', '2026-11-04T00:00:00Z'], ['scan', 'aaaaaaaaaaaa', 't', '2026-11-04T00:00:01Z'], ['stats', 'code', '2026-11-04T00:00:00Z', '2026-11-04T00:00:01Z', (object) []]]],
];
foreach ($edges as [$dedupe, $window, $edgeSteps]) {
    $store = new ArrayAttributionStore();
    $store->addMember('1')->addMember('2');
    $store->saveCode(new ReferralCode('aaaaaaaaaaaa', '1', 'x'));
    $program = new ReferralProgram($store, new SessionHasher('fixture-key'), new AttributionPolicy('first_touch', $window, $dedupe), static fn () => new DateTimeImmutable('2026-11-04T01:00:00Z'));
    $steps = [];
    foreach ($edgeSteps as $step) {
        if ($step[0] === 'scan') {
            array_splice($step, 3, 0, [(object) []]);
        }
        $steps[] = ['step' => $step, 'expected' => runStep($program, $step)];
    }
    $scenarios[] = ['policy' => ['model' => 'first_touch', 'windowSeconds' => $window, 'dedupeSeconds' => $dedupe], 'members' => [['1', null], ['2', null]],
        'codes' => [['aaaaaaaaaaaa', '1', 'x', 'active', null]], 'clock' => '2026-11-04T01:00:00Z', 'authorize' => false, 'steps' => $steps, 'end' => finish($store, ['1', '2'])];
}

// --- write -----------------------------------------------------------------

$out = [
    'generator' => 'scripts/generate_fixtures.php',
    'reference' => 'particle-academy/fancy-mlm@'.trim((string) shell_exec('git -C '.escapeshellarg($source).' rev-parse HEAD')),
    'plans' => $planRows,
    'rounding' => $rounding,
    'distribute' => $distribute,
    'text' => $text,
    'programs' => $scenarios,
];
$flags = JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_PRESERVE_ZERO_FRACTION;
$parts = [];
foreach ($out as $key => $value) {
    $body = is_array($value) && array_is_list($value)
        ? "[\n".implode(",\n", array_map(static fn ($row): string => json_encode($row, $flags), $value))."\n]"
        : json_encode($value, $flags);
    $parts[] = json_encode($key).': '.$body;
}
file_put_contents(__DIR__.'/../tests/fixtures/php-reference.json', "{\n".implode(",\n", $parts)."\n}\n");
echo json_encode(['plans' => count($planRows), 'rounding' => count($rounding), 'distribute' => count($distribute), 'text' => array_map(count(...), $text), 'programs' => count($scenarios)]), "\n";
