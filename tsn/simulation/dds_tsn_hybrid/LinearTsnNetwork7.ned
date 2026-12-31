package simulation.dds_tsn_hybrid;

import inet.networks.base.TsnNetworkBase;
import inet.node.ethernet.Eth100M;
import inet.node.tsn.TsnDevice;
import inet.node.tsn.TsnSwitch;

// 7-hop linear topology for the n-hop scalability sweep (H = 1..7).
// source -> sw1 -> sw2 -> sw3 -> sw4 -> sw5 -> sw6 -> sw7 -> sink
// Extends the 5-hop LinearTsnNetwork by two more switches so that the
// per-hop network delay can be measured cumulatively up to H_max^top = 7.
network LinearTsnNetwork7 extends TsnNetworkBase
{
    submodules:
        source: TsnDevice {
            @display("p=200,400");
        }
        sw1: TsnSwitch {
            @display("p=440,400");
        }
        sw2: TsnSwitch {
            @display("p=680,400");
        }
        sw3: TsnSwitch {
            @display("p=920,400");
        }
        sw4: TsnSwitch {
            @display("p=1160,400");
        }
        sw5: TsnSwitch {
            @display("p=1400,400");
        }
        sw6: TsnSwitch {
            @display("p=1640,400");
        }
        sw7: TsnSwitch {
            @display("p=1880,400");
        }
        sink: TsnDevice {
            @display("p=2120,400");
        }
    connections:
        source.ethg++ <--> Eth100M <--> sw1.ethg++;
        sw1.ethg++ <--> Eth100M <--> sw2.ethg++;
        sw2.ethg++ <--> Eth100M <--> sw3.ethg++;
        sw3.ethg++ <--> Eth100M <--> sw4.ethg++;
        sw4.ethg++ <--> Eth100M <--> sw5.ethg++;
        sw5.ethg++ <--> Eth100M <--> sw6.ethg++;
        sw6.ethg++ <--> Eth100M <--> sw7.ethg++;
        sw7.ethg++ <--> Eth100M <--> sink.ethg++;
}
