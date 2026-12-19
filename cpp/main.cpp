#include "book.hpp"
#include <chrono>
#include <iostream>
#include <sstream>
#include <string>
using namespace lob;

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Book book;
    std::vector<Fill> fills;
    std::string line;
    if (argc == 2 && (std::string(argv[1]) == "benchmark" || std::string(argv[1]) == "batch")) {
        using Clock = std::chrono::steady_clock;
        std::vector<Num> ns;
        ns.reserve(500000);
        Num total = 0;
        const bool batch = std::string(argv[1]) == "batch";
        Clock::time_point begin;
        for (Num i=0; i<102000; ++i) {
            if (i == 2000) begin = Clock::now();
            const Num id = i*4+1;
            for (auto c : {Command{'L',id,'B',99,10}, Command{'L',id+1,'S',101,5},
                           Command{'L',id+2,'B',101,3}, Command{'M',id+3,'B',0,2},
                           Command{'C',id,'-',0,0}}) {
                auto t = batch ? Clock::time_point{} : Clock::now();
                if (!book.apply(c,fills)) return 2;
                auto elapsed = batch ? Clock::duration{} : Clock::now()-t;
                if (i>=2000) {
                    if (!batch) ns.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count());
                    total += fills.size();
                }
            }
        }
        if (batch) {
            auto seconds = std::chrono::duration<double>(Clock::now()-begin).count();
            if (total != 200000) return 3;
            std::cout << 500000/seconds << '\n';
            return 0;
        }
        std::sort(ns.begin(),ns.end());
        std::cout << ns.size()<<','<<total<<','<<ns[249999]<<','<<ns[474999]<<','<<ns[494999]<<'\n';
        return 0;
    }
    if (argc != 1) return 2;
    while (std::getline(std::cin,line)) {
        Command c{};
        std::istringstream input(line);
        std::string extra;
        if (!(input>>c.kind>>c.id>>c.side>>c.price>>c.qty) || input>>extra) return 2;
        bool ok = book.apply(c,fills);
        std::cout << (ok ? "OK" : "REJECT") << ' ' << book.bid()<<' '<<book.ask();
        for (auto f : fills)
            std::cout<<' '<<f.maker<<':'<<f.taker<<':'<<f.price<<':'<<f.qty;
        std::cout<<'\n';
    }
    book.visit([](char side,Order o){
        std::cout<<"REST "<<side<<' '<<o.id<<' '<<o.price<<' '<<o.qty<<'\n';
    });
}
