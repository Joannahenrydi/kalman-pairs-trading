#pragma once
#include <algorithm>
#include <cstdint>
#include <iterator>
#include <list>
#include <map>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace lob {
using Num = std::int64_t;
struct Order { Num id, price, qty; };
struct Fill { Num maker, taker, price, qty; };
struct Command { char kind; Num id; char side; Num price, qty; };

class Book {
    using Queue = std::list<Order>;
    using Levels = std::map<Num, Queue>;
    struct Location { char side; Num price; Queue::iterator node; };
    Levels bids, asks;
    std::unordered_map<Num, Location> live;
    std::unordered_set<Num> seen;

public:
    Book() = default;
    Book(const Book&) = delete;
    Book& operator=(const Book&) = delete;
    Num bid() const { return bids.empty() ? 0 : bids.rbegin()->first; }
    Num ask() const { return asks.empty() ? 0 : asks.begin()->first; }

    // C cancels all remaining lots. M expires unfilled quantity immediately.
    bool apply(Command c, std::vector<Fill>& fills) {
        fills.clear();
        if (c.kind == 'C') {
            auto it = live.find(c.id);
            if (it == live.end() || c.side != '-' || c.price || c.qty) return false;
            auto [side, price, node] = it->second;
            auto& levels = side == 'B' ? bids : asks;
            auto level = levels.find(price);
            level->second.erase(node);
            if (level->second.empty()) levels.erase(level);
            live.erase(it);
            return true;
        }
        const bool buy = c.side == 'B';
        if ((!buy && c.side != 'S') || c.id <= 0 || c.qty <= 0 ||
            (c.kind != 'L' && c.kind != 'M') ||
            (c.kind == 'L' ? c.price <= 0 : c.price != 0) ||
            !seen.insert(c.id).second) return false;
        auto& opposite = buy ? asks : bids;
        while (c.qty && !opposite.empty()) {
            auto level = buy ? opposite.begin() : std::prev(opposite.end());
            const auto px = level->first;
            if (c.kind == 'L' && (buy ? px > c.price : px < c.price)) break;
            auto& q = level->second;
            auto& maker = q.front();
            const auto size = std::min(c.qty, maker.qty);
            fills.push_back({maker.id, c.id, px, size});
            c.qty -= size;
            maker.qty -= size;
            if (!maker.qty) {
                live.erase(maker.id);
                q.pop_front();
                if (q.empty()) opposite.erase(level);
            }
        }
        if (c.qty && c.kind == 'L') {
            auto& q = (buy ? bids : asks)[c.price];
            q.push_back({c.id,c.price,c.qty});
            live.emplace(c.id, Location{c.side,c.price,std::prev(q.end())});
        }
        return true;
    }

    template<class Visitor> void visit(Visitor f) const {
        for (const auto& [p,q] : bids) for (auto& o : q) f('B',o);
        for (const auto& [p,q] : asks) for (auto& o : q) f('S',o);
    }
};
}
